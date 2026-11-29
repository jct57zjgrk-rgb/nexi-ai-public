# NEXI AI — első webes és Windowsos platformalap

Ez egy különálló, többfelhasználós NEXI-platform előkészítő csomag. Nem írja át és nem importálja a régi helyi DANI AI memóriáját, beszélgetéseit vagy dokumentumait.

## Tartalom

- FastAPI backend és reszponzív webes UI
- Supabase Auth + Postgres Row Level Security
- Felhasználónként elkülönített beszélgetések és üzenetek
- OpenAI Responses API a szerveren tárolt API-kulccsal
- Szerveroldali havi használati korlát: 25 ingyenes / 500 prémium üzenet
- Stripe Checkout, Customer Portal és aláírás-ellenőrzött webhook
- Fiókadat-export és fióktörlés
- PyWebView Windows-kliens, amely a publikus URL-t nyitja meg

## Fejlesztői indítás

1. Készíts új Supabase-projektet.
2. Futtasd a `supabase/migrations/001_initial_schema.sql` teljes tartalmát a Supabase SQL Editorban.
3. Másold az `.env.example` fájlt `.env` néven, és töltsd ki a Supabase/OpenAI adatokat.
4. A helyi teszt URL-je legyen `PUBLIC_BASE_URL=http://127.0.0.1:8000`.
5. Futtasd a `start_local.bat` fájlt, majd nyisd meg a `http://127.0.0.1:8000` címet.

## Élesítés előtt szükséges

A README_NEXI_PUBLIC_HU.txt részletesen leírja a Supabase, OpenAI, Stripe, Render, SMTP és Windows build beállításait. A privacy és terms HTML jelenleg csak kitöltendő jogi sablon, nem használható változtatás nélkül éles szolgáltatásként.

A Render ingyenes csomagja csak tesztelésre való: 15 perc inaktivitás után leállhat, és az első kérés lassú lehet. Éles szolgáltatás előtt folyamatosan futó szervercsomagra, saját domainre, SMTP-re, jogi ellenőrzésre, backupra és biztonsági felülvizsgálatra van szükség.

## Teszt

```powershell
py -m pip install -r requirements.txt
py -m py_compile main.py desktop_public.py
py -m unittest discover -s tests -v
```

A Stripe Price ID szándékosan nincs előre beállítva. A Premium fizetési gomb csak akkor aktiválódik, ha létrehoztad a saját Stripe terméket/árat, és a szerveren beállítottad a `STRIPE_PREMIUM_PRICE_ID` értéket.
