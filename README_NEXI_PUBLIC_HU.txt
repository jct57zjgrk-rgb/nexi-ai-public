NEXI AI – WEB + WINDOWS STARTER
==================================

MIT TARTALMAZ?
- FastAPI backend (main.py)
- Reszponziv webes felulet regisztracioval/bejelentkezessel
- Supabase Auth + Postgres adattar, felhasznalonkenti RLS izolacioval
- OpenAI Responses API hivas szerveroldali API-kulccsal
- Ingyenes es Premium havi uzenetkeret (alap: 25 / 500)
- Stripe Checkout + Customer Portal + webhook integracio (test mode-hoz)
- Sajat adat export es fioktorles
- Windows WebView kliens, amely a publikus URL-t nyitja meg

FONTOS ELKULONITES
Ez egy KULON nyilvanos platform. Dani jelenlegi helyi JSON fajljait,
memoriajat, beszelgeteseit, dokumentumait es a helyi API-kulcsat nem importalja.
Minden nyilvanos felhasznalonak kulon Supabase Auth azonossaga es sajat sorai vannak.
A regi, személyes DANI AI helyi app ettol fuggetlenul megmarad; a nyilvanos platform uj neve NEXI AI.

ELSO KOR: SUPABASE PROJEKT
1. Hozz letre uj projektet a https://supabase.com oldalon.
2. Nyisd meg: SQL Editor -> New query.
3. Masold be a supabase/migrations/001_initial_schema.sql TELJES tartalmat,
   futtasd le egyszer.
4. Project Settings / API oldalon keresd ki:
   - Project URL
   - anon/publishable key
   - legacy service_role JWT kulcs (CSAK SZERVERRE, SOHA NE BÖNGÉSZŐBE)
5. Authentication / Providers: engedélyezd az Email szolgáltatót és az email megerősítést.
6. Authentication / URL Configuration: a Site URL legyen a publikus webcím.
   Add hozzá az engedélyezett redirect címekhez a teszt és a végleges webcímet,
   valamint helyi fejlesztéshez: http://127.0.0.1:8000/**
7. Éles felhasználóknak állíts be saját SMTP-szolgáltatót. A Supabase alapértelmezett
   levelezője csak kipróbálásra való: jelenleg 2 e-mail/óra a korlát, és az e-maileket
   csak előzetesen engedélyezett csapattag-címekre küldi. Nyilvános regisztrációhoz
   saját SMTP szükséges. DKIM/SPF/DMARC beállításokat is végezz el.

MÁSODIK KÖR: OPENAI API
1. Készíts külön OpenAI API-kulcsot a https://platform.openai.com/api-keys oldalon.
2. Állíts be API billinget és költési limiteket.
3. A kulcs csak az alkalmazás szerverén legyen beállítva OPENAI_API_KEY néven.
4. Alapmodell: gpt-6-luna; átállítható OPENAI_MODEL környezeti változóval.
5. A ChatGPT Go/Plus/Pro előfizetés nem fedezi ezt az API-használatot.

HARMADIK KÖR: HELYI PRÓBA
1. Másold az .env.example fájlt .env néven.
2. A .env fájlban add meg a Supabase URL-t, anon key-t, service role key-t,
   és az OpenAI API-kulcsot.
3. A STRIPE változókat hagyd üresen egyelőre.
4. Futtasd a start_local.bat fájlt.
5. Böngésző: http://127.0.0.1:8000
6. Regisztrálj egy teszt email címmel, erősítsd meg az emailt, majd lépj be.

NEGYEDIK KÖR: STRIPE TESZT FIZETÉS
1. Hozz létre Stripe-fiókot. Magyarország a Stripe által támogatott országok között van.
2. Először TEST módban hozz létre havi ismétlődő Premium terméket és árat.
3. A létrejött Price ID kerüljön a STRIPE_PREMIUM_PRICE_ID változóba. Az árat Dani választja ki, ez a csomag nem hoz létre terméket a Stripe-fiókban.
4. STRIPE_SECRET_KEY = teszt módú titkos kulcs (sk_test_...).
5. Hozz létre webhook endpointot: https://A-PUBLIC-URL/api/stripe/webhook
   Figyelt események:
   - checkout.session.completed
   - customer.subscription.created
   - customer.subscription.updated
   - customer.subscription.deleted
6. A webhook aláírókulcsot (whsec_...) állítsd STRIPE_WEBHOOK_SECRET néven.
7. Kapcsold be a Stripe Customer Portal funkciót.
8. Az éles módra váltás előtt ellenőrizd a termék árát, ÁFA/adó beállításait,
   számlázást, lemondási és visszatérítési folyamatot.

ÖTÖDIK KÖR: HOSTING / WEBOLDAL
A Render egy egyszerű teszttelepítési út. A render.yaml a Free csomagot használja,
ami bemutatóhoz jó, de nem üzemi szolgáltatáshoz: 15 perc tétlenség után leállhat,
és az első új kérésnél körülbelül egy percet is várhat. Éles induláshoz folyamatos,
megbízható futású fizetős szervercsomag szükséges.

1. Hozz létre privát GitHub repository-t, és töltsd fel a teljes NEXI_PUBLIC_STARTER
   mappát. A .env fájlt SOHA ne töltsd fel.
2. Render Dashboard -> New -> Web Service -> válaszd ki a repository-t.
3. Build command: pip install -r requirements.txt
4. Start command: uvicorn main:app --host 0.0.0.0 --port $PORT
5. Health check path: /health
6. Add hozzá a környezeti változókat az .env.example alapján. A titkos változókat
   a Render Dashboardon add meg, ne Gitben.
7. Állítsd PUBLIC_BASE_URL értékét a tényleges https:// címedre.
8. A kapott Render URL-t vedd fel a Supabase Auth URL Configuration allowlistbe.
9. Végleges domainhez állíts be DNS rekordot a Render útmutatója alapján.

WINDOWS KLIENS
1. A webes oldal telepítése után nyisd meg a projektben a nexi_public_url.txt.example
   fájlt, és másold át nexi_public_url.txt néven (vagy az EXE első indításakor írd be a címet).
2. A Windows EXE készítéséhez futtasd a build_nexi_public_windows.bat fájlt.
3. Az EXE itt jön létre: NEXI_PUBLIC_DESKTOP\NEXI AI.exe
4. Első indításkor add meg a publikus HTTPS webcímet.

ALAPÉRTELMEZETT HASZNÁLATI KERET
- Free: 25 üzenet / hónap
- Premium: 500 üzenet / hónap
A Supabase SQL függvényben is ugyanezek a limitértékek vannak. Ha módosítod a
keretet, a SQL függvényt és a backend környezeti változóit is azonos értékre kell állítani.
A pontos Premium árat Dani választja ki, ezért a fizetési gomb addig nem aktív,
amíg Stripe Price ID nincs beállítva.

BIZTONSÁG / ADATVÉDELEM
- A SUPABASE_SERVICE_ROLE_KEY, OPENAI_API_KEY, STRIPE_SECRET_KEY és
  STRIPE_WEBHOOK_SECRET csak a backend titkos környezeti változói lehetnek.
- A böngésző csak a Supabase anon/publishable kulcsot látja; az RLS védi a sorokat.
- Az API-kérések ellenőrzik a Supabase bejelentkezési tokent.
- A havi keretet adatbázis-függvény kezeli atomikusan.
- A kártyaadatot a NEXI nem kezeli; a Stripe Checkout fogadja.
- A felhasználói üzeneteket a szerver az OpenAI API-nak továbbítja. Ne kérjen a
  felhasználó jelszót, bankkártyaadatot vagy más különösen érzékeny adatot a chatbe.
- A public MVP első köre jelenleg chatet, fiókot, beszélgetéslistát és havi keretet tartalmaz.
  A feltöltött dokumentumok, személyes tanulási memória és publikus Autopilot későbbi
  külön fejlesztési fázis. A helyi Autopilot/PC-vezérlés nem kerülhet a központi szerverre;
  később külön Windowsos helyi segédprogram kapcsolódhat a felhasználó gépéhez,
  minden művelethez felhasználói engedéllyel.
- A privacy.html és terms.html KIZÁRÓLAG KITÖLTENDŐ SABLON. Nyilvános, fizetős
  indulás előtt magyar/EU jogi szakemberrel véglegesíteni kell. Töltsd ki a
  szolgáltató adatait, adatmegőrzést, jogalapokat, jogokat, panaszkezelést,
  árazást, adózást és lemondási feltételeket.
- Nyilvános indítás előtt szükséges még: SMTP, adatvédelmi/jogi ellenőrzés,
  biztonsági teszt, backup/monitoring, visszaélésvédelem, költségfigyelés,
  adminisztrátori panel és incidenskezelési folyamat.

TESZTEK
A backend szintaxisellenőrzése: py_compile.
Kiegészítő helper tesztek: py -m unittest discover -s tests

Ez egy első nyilvános platform-alap, nem kész, éles üzemi szolgáltatás. A külső
Supabase, OpenAI, Stripe, SMTP, tárhely és domain beállításokat a tulajdonosnak
kell létrehoznia és jóváhagynia. A nyilvános induláshoz jogi, adózási, biztonsági,
terhelési és adatvédelmi ellenőrzés szükséges.

TULAJDONOSI ADMINFELULET
- URL: /owner-console (nincs nyilvános menüben vagy linkként feltüntetve).
- Az admin API minden kérésnél ellenőrzi a bejelentkezett Supabase felhasználó UUID-ját az OWNER_USER_ID értékkel.
- Az URL ismerete önmagában nem ad jogosultságot; a jogosultságot a szerver ellenőrzi.
- Az OWNER_USER_ID és a Supabase service role kulcs kizárólag szerveroldali titok.
