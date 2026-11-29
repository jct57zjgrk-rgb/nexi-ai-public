from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
STATIC_DIR = BASE_DIR / "static"
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
OPENAI_API_URL = "https://api.openai.com/v1/responses"
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PREMIUM_PRICE_ID = os.getenv("STRIPE_PREMIUM_PRICE_ID", "")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
OWNER_USER_ID = os.getenv("OWNER_USER_ID", "").strip()
FREE_MONTHLY_LIMIT = max(1, int(os.getenv("FREE_MONTHLY_LIMIT", "25")))
PREMIUM_MONTHLY_LIMIT = max(FREE_MONTHLY_LIMIT, int(os.getenv("PREMIUM_MONTHLY_LIMIT", "500")))
MAX_INPUT_CHARS = 4000
MAX_HISTORY_MESSAGES = 12
HTTP_TIMEOUT = (8, 90)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("nexi-public")
app = FastAPI(title="NEXI PUBLIC API", version="0.1.0")
if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)
    conversation_id: str | None = None


class CheckoutRequest(BaseModel):
    interval: str = Field(default="month", pattern="^(month|year)$")


def require_supabase() -> None:
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise HTTPException(503, "A Supabase még nincs beállítva a szerveren.")


def auth_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    require_supabase()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Jelentkezz be a NEXI használatához.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        response = requests.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={"apikey": SUPABASE_ANON_KEY, "Authorization": f"Bearer {token}"},
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException:
        raise HTTPException(503, "A bejelentkezési szolgáltatás most nem érhető el.")
    if response.status_code != 200:
        raise HTTPException(401, "A munkamenet lejárt. Jelentkezz be újra.")
    user = response.json()
    if not user.get("id"):
        raise HTTPException(401, "Érvénytelen felhasználói munkamenet.")
    return {"id": user["id"], "email": user.get("email", ""), "metadata": user.get("user_metadata") or {}}


def supabase_request(
    path: str,
    *,
    method: str = "GET",
    user_token: str | None = None,
    admin: bool = False,
    params: dict[str, Any] | None = None,
    body: Any = None,
    prefer: str | None = None,
) -> Any:
    require_supabase()
    if admin:
        key = SUPABASE_SERVICE_ROLE_KEY
        token = SUPABASE_SERVICE_ROLE_KEY
        if not key:
            raise HTTPException(503, "A Supabase szerveroldali kulcsa nincs beállítva.")
    else:
        key = SUPABASE_ANON_KEY
        token = user_token
        if not token:
            raise HTTPException(401, "Hiányzó bejelentkezési token.")
    headers = {"apikey": key, "Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    try:
        response = requests.request(
            method, f"{SUPABASE_URL}/rest/v1/{path.lstrip('/')}",
            headers=headers, params=params, json=body, timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException:
        logger.exception("Supabase request failed: %s %s", method, path)
        raise HTTPException(503, "Az adatbázis most nem érhető el.")
    if response.status_code >= 400:
        try:
            details = response.json().get("message") or response.json().get("error")
        except Exception:
            details = None
        logger.error("Supabase error %s on %s: %s", response.status_code, path, details)
        if response.status_code in (401, 403):
            raise HTTPException(response.status_code, "Nincs jogosultságod ehhez az adathoz.")
        raise HTTPException(502, "Az adatbázis-művelet nem sikerült.")
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return None


def current_month_start() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-01")


def profile_and_subscription(user: dict[str, Any], token: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    profiles = supabase_request("profiles", user_token=token, params={
        "select": "display_name,created_at", "id": f"eq.{user['id']}", "limit": "1"
    }) or []
    subs = supabase_request("subscriptions", user_token=token, params={
        "select": "status,price_id,current_period_end", "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    return (profiles[0] if profiles else {}), (subs[0] if subs else None)


def get_usage(user: dict[str, Any], token: str) -> int:
    rows = supabase_request("usage_monthly", user_token=token, params={
        "select": "request_count", "user_id": f"eq.{user['id']}",
        "period_start": f"eq.{current_month_start()}", "limit": "1"
    }) or []
    return int(rows[0].get("request_count", 0)) if rows else 0


def is_premium(subscription: dict[str, Any] | None) -> bool:
    return bool(subscription and subscription.get("status") in ("active", "trialing"))


def premium_billing_ready() -> bool:
    return all((STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_PREMIUM_PRICE_ID, SUPABASE_SERVICE_ROLE_KEY))


def create_openai_reply(history: list[dict[str, str]], message: str) -> tuple[str, dict[str, Any]]:
    if not OPENAI_API_KEY:
        raise HTTPException(503, "A NEXI AI-modell nincs beállítva a szerveren.")
    instructions = (
        "A neved NEXI. A NEXI PUBLIC magyar nyelvű AI-asszisztense vagy. "
        "Válaszolj természetes, helyes magyar nyelven, tegezve. Légy pontos, "
        "rövid és segítőkész. Ne találj ki tényeket, forrásokat vagy képességeket. "
        "Nem férsz hozzá a felhasználó eszközéhez, hacsak nincs külön helyi kliens "
        "és jóváhagyott művelet. Ne állítsd, hogy elvégeztél valamit, ha csak tanácsot adtál."
    )
    input_items: list[dict[str, str]] = []
    for item in history[-MAX_HISTORY_MESSAGES:]:
        if item.get("role") in ("user", "assistant"):
            input_items.append({"role": item["role"], "content": str(item.get("content", ""))[:MAX_INPUT_CHARS]})
    input_items.append({"role": "user", "content": message})
    try:
        response = requests.post(
            OPENAI_API_URL,
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
            json={"model": OPENAI_MODEL, "instructions": instructions, "input": input_items,
                  "max_output_tokens": 700, "store": False},
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException:
        logger.exception("OpenAI request failed")
        raise HTTPException(503, "A NEXI AI-szolgáltatás most nem érhető el.")
    if response.status_code >= 400:
        logger.error("OpenAI API returned %s: %s", response.status_code, response.text[:1000])
        if response.status_code == 429:
            raise HTTPException(429, "A NEXI AI kapacitása most elfogyott. Próbáld újra később.")
        raise HTTPException(502, "A NEXI AI nem tudott most választ készíteni.")
    payload = response.json()
    text = payload.get("output_text")
    if not text:
        chunks: list[str] = []
        for item in payload.get("output", []):
            if isinstance(item, dict):
                for content in item.get("content", []):
                    if content.get("type") in ("output_text", "text"):
                        chunks.append(str(content.get("text", "")))
        text = "\n".join(chunks).strip()
    if not text:
        raise HTTPException(502, "A NEXI AI üres választ adott.")
    return str(text).strip(), payload.get("usage") or {}


def quota_rpc(name: str, token: str) -> dict[str, Any]:
    result = supabase_request(f"rpc/{name}", method="POST", user_token=token, body={})
    if isinstance(result, list) and result:
        return result[0]
    if isinstance(result, dict):
        return result
    raise HTTPException(502, "A használati keret ellenőrzése nem sikerült.")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/privacy", include_in_schema=False)
def privacy() -> FileResponse:
    return FileResponse(STATIC_DIR / "privacy.html")


@app.get("/terms", include_in_schema=False)
def terms() -> FileResponse:
    return FileResponse(STATIC_DIR / "terms.html")


@app.get("/owner-console", include_in_schema=False)
def owner_console() -> FileResponse:
    # The URL is intentionally unlinked from the public interface. Data access is
    # separately protected by require_owner; knowing this path grants no privileges.
    return FileResponse(STATIC_DIR / "owner.html")


def require_owner(user: dict[str, Any]) -> None:
    if not OWNER_USER_ID or not hmac.compare_digest(str(user.get("id", "")), OWNER_USER_ID):
        # Return 404 rather than disclose that an owner console exists.
        raise HTTPException(404, "Az oldal nem található.")
    if not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(503, "A szerver adminisztrációs kulcsa nincs beállítva.")


@app.get("/api/owner/overview")
def owner_overview(user: dict[str, Any] = Depends(auth_user)) -> dict[str, Any]:
    require_owner(user)
    def exact_count(table: str) -> int | None:
        try:
            response = requests.get(
                f"{SUPABASE_URL}/rest/v1/{table}",
                headers={"apikey": SUPABASE_SERVICE_ROLE_KEY,
                         "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
                         "Prefer": "count=exact", "Range": "0-0"},
                params={"select": "*"}, timeout=HTTP_TIMEOUT,
            )
            if response.status_code >= 400:
                return None
            content_range = response.headers.get("content-range", "")
            total = content_range.rsplit("/", 1)[-1]
            return int(total) if total.isdigit() else None
        except (requests.RequestException, ValueError):
            return None
    return {
        "service": "NEXI AI",
        "owner_email": user.get("email", ""),
        "counts": {
            "users": exact_count("profiles"),
            "conversations": exact_count("conversations"),
            "subscriptions": exact_count("subscriptions"),
        },
        "billing_configured": premium_billing_ready(),
        "ai_configured": bool(OPENAI_API_KEY),
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "nexi-ai"}


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    return {"supabase_url": SUPABASE_URL, "supabase_anon_key": SUPABASE_ANON_KEY,
            "premium_enabled": premium_billing_ready(),
            "free_monthly_limit": FREE_MONTHLY_LIMIT, "premium_monthly_limit": PREMIUM_MONTHLY_LIMIT,
            "model_name": OPENAI_MODEL}


@app.get("/api/me")
def me(user: dict[str, Any] = Depends(auth_user), authorization: str = Header(...)) -> dict[str, Any]:
    token = authorization.split(" ", 1)[1].strip()
    profile, subscription = profile_and_subscription(user, token)
    premium = is_premium(subscription)
    usage = get_usage(user, token)
    limit = PREMIUM_MONTHLY_LIMIT if premium else FREE_MONTHLY_LIMIT
    return {"id": user["id"], "email": user["email"],
            "display_name": profile.get("display_name") or user.get("metadata", {}).get("display_name") or "",
            "plan": "premium" if premium else "free",
            "subscription_status": subscription.get("status", "free") if subscription else "free",
            "current_period_end": subscription.get("current_period_end") if subscription else None,
            "usage": usage, "monthly_limit": limit,
            "premium_enabled": bool(STRIPE_SECRET_KEY and STRIPE_PREMIUM_PRICE_ID)}


@app.get("/api/conversations")
def list_conversations(user: dict[str, Any] = Depends(auth_user), authorization: str = Header(...)) -> dict[str, Any]:
    token = authorization.split(" ", 1)[1].strip()
    rows = supabase_request("conversations", user_token=token, params={
        "select": "id,title,created_at,updated_at", "user_id": f"eq.{user['id']}",
        "order": "updated_at.desc", "limit": "50"
    }) or []
    return {"conversations": rows}


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: dict[str, Any] = Depends(auth_user), authorization: str = Header(...)) -> dict[str, Any]:
    token = authorization.split(" ", 1)[1].strip()
    try:
        uuid.UUID(conversation_id)
    except ValueError:
        raise HTTPException(400, "Érvénytelen beszélgetésazonosító.")
    conversations = supabase_request("conversations", user_token=token, params={
        "select": "id,title,created_at,updated_at", "id": f"eq.{conversation_id}",
        "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    if not conversations:
        raise HTTPException(404, "A beszélgetés nem található.")
    messages = supabase_request("messages", user_token=token, params={
        "select": "id,role,content,created_at", "conversation_id": f"eq.{conversation_id}",
        "user_id": f"eq.{user['id']}", "order": "created_at.asc", "limit": "200"
    }) or []
    return {**conversations[0], "messages": messages}


@app.post("/api/chat")
def chat(body: ChatRequest, user: dict[str, Any] = Depends(auth_user), authorization: str = Header(...)) -> dict[str, Any]:
    token = authorization.split(" ", 1)[1].strip()
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Írj egy üzenetet NEXI-nek.")
    if body.conversation_id:
        try:
            uuid.UUID(body.conversation_id)
        except ValueError:
            raise HTTPException(400, "Érvénytelen beszélgetésazonosító.")
        existing = supabase_request("conversations", user_token=token, params={
            "select": "id,title", "id": f"eq.{body.conversation_id}",
            "user_id": f"eq.{user['id']}", "limit": "1"
        }) or []
        if not existing:
            raise HTTPException(404, "A beszélgetés nem található.")
        conversation_id = body.conversation_id
        title = existing[0].get("title") or "Beszélgetés"
    else:
        title = " ".join(message.split())[:70] or "Új beszélgetés"
        created = supabase_request("conversations", method="POST", user_token=token,
            body={"user_id": user["id"], "title": title}, prefer="return=representation") or []
        if not created:
            raise HTTPException(502, "Nem sikerült létrehozni a beszélgetést.")
        conversation_id = created[0]["id"]
    quota = quota_rpc("consume_chat_quota", token)
    if not quota.get("allowed"):
        raise HTTPException(429, f"Elérted a havi keretedet ({quota.get('limit', FREE_MONTHLY_LIMIT)} üzenet). Válthatsz prémiumra.")
    history = supabase_request("messages", user_token=token, params={
        "select": "role,content", "conversation_id": f"eq.{conversation_id}",
        "user_id": f"eq.{user['id']}", "order": "created_at.desc", "limit": str(MAX_HISTORY_MESSAGES)
    }) or []
    history.reverse()
    try:
        reply, usage = create_openai_reply(history, message)
    except Exception as error:
        try:
            supabase_request("rpc/refund_chat_quota", method="POST", admin=True, body={"p_user_id": user["id"]})
        except Exception:
            logger.exception("Could not refund quota after generation error")
        if isinstance(error, HTTPException):
            raise
        logger.exception("Unexpected AI generation failure")
        raise HTTPException(502, "NEXI nem tudta most befejezni a választ.")
    user_timestamp = datetime.now(timezone.utc).isoformat()
    assistant_timestamp = datetime.now(timezone.utc).isoformat()
    try:
        supabase_request("messages", method="POST", user_token=token, body=[
            {"user_id": user["id"], "conversation_id": conversation_id, "role": "user", "content": message, "created_at": user_timestamp},
            {"user_id": user["id"], "conversation_id": conversation_id, "role": "assistant", "content": reply, "created_at": assistant_timestamp},
        ], prefer="return=minimal")
        supabase_request("conversations", method="PATCH", user_token=token,
            params={"id": f"eq.{conversation_id}", "user_id": f"eq.{user['id']}"},
            body={"updated_at": assistant_timestamp}, prefer="return=minimal")
    except Exception:
        try:
            supabase_request("rpc/refund_chat_quota", method="POST", admin=True, body={"p_user_id": user["id"]})
        except Exception:
            logger.exception("Could not refund quota after persistence error")
        logger.exception("Could not persist generated NEXI reply")
        raise HTTPException(502, "A választ elkészítettem, de nem sikerült elmenteni a beszélgetést.")
    return {"reply": reply, "conversation_id": conversation_id, "title": title,
            "usage": {"input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens")}, "quota": quota}


@app.get("/api/account/export")
def export_account(user: dict[str, Any] = Depends(auth_user), authorization: str = Header(...)) -> dict[str, Any]:
    token = authorization.split(" ", 1)[1].strip()
    profiles = supabase_request("profiles", user_token=token, params={
        "select": "id,display_name,created_at,terms_accepted_at,terms_version", "id": f"eq.{user['id']}", "limit": "1"
    }) or []
    conversations = supabase_request("conversations", user_token=token, params={
        "select": "id,title,created_at,updated_at", "user_id": f"eq.{user['id']}", "order": "created_at.asc", "limit": "500"
    }) or []
    messages = supabase_request("messages", user_token=token, params={
        "select": "conversation_id,role,content,created_at", "user_id": f"eq.{user['id']}", "order": "created_at.asc", "limit": "10000"
    }) or []
    subscription = supabase_request("subscriptions", user_token=token, params={
        "select": "status,price_id,current_period_end,updated_at", "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    return {"exported_at": datetime.now(timezone.utc).isoformat(),
            "account": {"id": user["id"], "email": user.get("email", "")},
            "profile": profiles[0] if profiles else {},
            "subscription": subscription[0] if subscription else {"status": "free"},
            "conversations": conversations, "messages": messages}


@app.delete("/api/account")
def delete_account(user: dict[str, Any] = Depends(auth_user)) -> dict[str, bool]:
    if not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(503, "A biztonságos fióktörlés nincs beállítva a szerveren.")
    private_rows = supabase_request("subscriptions", admin=True, params={
        "select": "stripe_customer_id,stripe_subscription_id,status", "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    if private_rows:
        sub = private_rows[0]
        subscription_id = sub.get("stripe_subscription_id")
        if subscription_id and sub.get("status") in ("active", "trialing", "past_due", "incomplete"):
            if not STRIPE_SECRET_KEY:
                raise HTTPException(503, "Aktív előfizetés tartozik a fiókhoz. Előbb mondd le az előfizetést.")
            try:
                cancel = requests.delete(f"https://api.stripe.com/v1/subscriptions/{subscription_id}",
                                         auth=(STRIPE_SECRET_KEY, ""), timeout=HTTP_TIMEOUT)
            except requests.RequestException:
                raise HTTPException(503, "Az előfizetést most nem sikerült lemondani; a fiók nem lett törölve.")
            if cancel.status_code >= 400:
                logger.error("Stripe cancellation failed during account deletion: %s", cancel.text[:800])
                raise HTTPException(502, "Az előfizetést nem sikerült lemondani; a fiók nem lett törölve.")
    try:
        response = requests.delete(f"{SUPABASE_URL}/auth/v1/admin/users/{user['id']}", headers={
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
        }, timeout=HTTP_TIMEOUT)
    except requests.RequestException:
        raise HTTPException(503, "A fióktörlési szolgáltatás most nem érhető el.")
    if response.status_code >= 300:
        logger.error("Supabase account deletion failed: %s", response.text[:800])
        raise HTTPException(502, "A fiókot most nem sikerült törölni.")
    return {"success": True}


def stripe_form_post(endpoint: str, fields: dict[str, str]) -> dict[str, Any]:
    if not STRIPE_SECRET_KEY:
        raise HTTPException(503, "A fizetés még nincs beállítva.")
    try:
        response = requests.post(f"https://api.stripe.com/v1/{endpoint}", auth=(STRIPE_SECRET_KEY, ""), data=fields, timeout=HTTP_TIMEOUT)
    except requests.RequestException:
        raise HTTPException(503, "A fizetési szolgáltatás most nem érhető el.")
    if response.status_code >= 400:
        logger.error("Stripe error: %s", response.text[:1000])
        raise HTTPException(502, "A fizetési művelet nem sikerült.")
    return response.json()


@app.post("/api/billing/checkout")
def billing_checkout(body: CheckoutRequest, user: dict[str, Any] = Depends(auth_user)) -> dict[str, str]:
    if not premium_billing_ready():
        raise HTTPException(503, "A prémium fizetés még nincs teljesen konfigurálva (Stripe kulcs, webhook, Price ID és Supabase service key szükséges).")
    subs = supabase_request("subscriptions", admin=True, params={
        "select": "stripe_customer_id", "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    fields: dict[str, str] = {
        "mode": "subscription", "success_url": f"{PUBLIC_BASE_URL}/?billing=success",
        "cancel_url": f"{PUBLIC_BASE_URL}/?billing=cancel",
        "line_items[0][price]": STRIPE_PREMIUM_PRICE_ID, "line_items[0][quantity]": "1",
        "client_reference_id": user["id"], "metadata[user_id]": user["id"],
        "subscription_data[metadata][user_id]": user["id"],
    }
    customer_id = subs[0].get("stripe_customer_id") if subs else None
    if customer_id:
        fields["customer"] = customer_id
    else:
        fields["customer_email"] = user.get("email", "")
    session = stripe_form_post("checkout/sessions", fields)
    return {"url": session["url"]}


@app.post("/api/billing/portal")
def billing_portal(user: dict[str, Any] = Depends(auth_user)) -> dict[str, str]:
    subs = supabase_request("subscriptions", admin=True, params={
        "select": "stripe_customer_id", "user_id": f"eq.{user['id']}", "limit": "1"
    }) or []
    customer_id = subs[0].get("stripe_customer_id") if subs else None
    if not customer_id:
        raise HTTPException(404, "Ehhez a fiókhoz még nem tartozik fizetési profil.")
    session = stripe_form_post("billing_portal/sessions", {"customer": customer_id, "return_url": PUBLIC_BASE_URL})
    return {"url": session["url"]}


def verify_stripe_signature(payload: bytes, signature_header: str) -> bool:
    if not STRIPE_WEBHOOK_SECRET:
        return False
    parts: dict[str, list[str]] = {}
    for part in signature_header.split(","):
        if "=" in part:
            key, value = part.split("=", 1)
            parts.setdefault(key, []).append(value)
    timestamps = parts.get("t", [])
    if not timestamps:
        return False
    try:
        timestamp = int(timestamps[0])
    except ValueError:
        return False
    if abs(time.time() - timestamp) > 300:
        return False
    signed = str(timestamp).encode() + b"." + payload
    expected = hmac.new(STRIPE_WEBHOOK_SECRET.encode(), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, candidate) for candidate in parts.get("v1", []))


def admin_upsert_subscription(row: dict[str, Any]) -> None:
    supabase_request("subscriptions?on_conflict=user_id", method="POST", admin=True,
                     body=row, prefer="resolution=merge-duplicates,return=minimal")


@app.post("/api/stripe/webhook")
async def stripe_webhook(request: Request, stripe_signature: str | None = Header(default=None)) -> JSONResponse:
    payload = await request.body()
    if not stripe_signature or not verify_stripe_signature(payload, stripe_signature):
        raise HTTPException(400, "Érvénytelen Stripe webhook aláírás.")
    try:
        event = json.loads(payload)
    except json.JSONDecodeError:
        raise HTTPException(400, "Hibás webhook-adat.")
    event_type = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    if event_type in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        metadata = obj.get("metadata") or {}
        user_id = metadata.get("user_id")
        if not user_id:
            logger.warning("Stripe subscription event has no user_id metadata")
            return JSONResponse({"received": True, "ignored": True})
        items = ((obj.get("items") or {}).get("data") or [])
        price_id = (items[0].get("price") or {}).get("id") if items else None
        existing_user = supabase_request("profiles", admin=True, params={
            "select": "id", "id": f"eq.{user_id}", "limit": "1"
        }) or []
        if not existing_user:
            return JSONResponse({"received": True, "ignored": True})
        row = {"user_id": user_id, "stripe_customer_id": obj.get("customer"),
               "stripe_subscription_id": obj.get("id"),
               "status": "canceled" if event_type.endswith("deleted") else obj.get("status", "inactive"),
               "price_id": price_id,
               "current_period_end": datetime.fromtimestamp(obj["current_period_end"], timezone.utc).isoformat() if obj.get("current_period_end") else None,
               "updated_at": datetime.now(timezone.utc).isoformat()}
        admin_upsert_subscription(row)
    elif event_type == "checkout.session.completed":
        metadata = obj.get("metadata") or {}
        user_id = metadata.get("user_id") or obj.get("client_reference_id")
        if user_id and obj.get("customer") and obj.get("subscription"):
            existing_user = supabase_request("profiles", admin=True, params={
                "select": "id", "id": f"eq.{user_id}", "limit": "1"
            }) or []
            if not existing_user:
                return JSONResponse({"received": True, "ignored": True})
            # Use PATCH for an existing row so a late checkout.completed event
            # cannot reset an already-active subscription to the table default.
            existing_subscription = supabase_request("subscriptions", admin=True, params={
                "select": "user_id", "user_id": f"eq.{user_id}", "limit": "1"
            }) or []
            patch_data = {"stripe_customer_id": obj.get("customer"),
                          "stripe_subscription_id": obj.get("subscription"),
                          "updated_at": datetime.now(timezone.utc).isoformat()}
            if existing_subscription:
                supabase_request("subscriptions", method="PATCH", admin=True,
                    params={"user_id": f"eq.{user_id}"}, body=patch_data, prefer="return=minimal")
            else:
                admin_upsert_subscription({"user_id": user_id, **patch_data, "status": "free"})
    return JSONResponse({"received": True})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "A kérést nem sikerült feldolgozni."
    return JSONResponse({"error": detail}, status_code=exc.status_code)
