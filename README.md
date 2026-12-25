# Domaća radnja – online prodavnica (Python / Django + PostgreSQL + Docker)

Projekat iz predmeta OPPPA 2026 · osnova: **Online prodavnica** · autor: **Anita Mijatović 355/2026**

## Brzo pokretanje (jedna komanda)

```bash
make up
```

`make up` napravi `.env` iz `.env.example` (ako ga nema) i pokrene `docker compose up --build`.
Bez `make`-a: `cp .env.example .env && docker compose up --build`. Otvori http://localhost:8000.
Lozinke nisu upisane u `docker-compose.yml`: dolaze samo iz `.env`, koji nije u Git-u.

### Testni korisnici (pravi ih `seed_demo`, samo lokalno: `SEED_DEMO=1`)

| Uloga | Korisničko ime | Lozinka | Šta može |
|---|---|---|---|
| Kupac | `kupac` (i `kupac2`) | `Kupac2026!` | poručuje, plaća karticom (simulacija), otkazuje, traži povraćaj, briše nalog |
| Operater | `operater` | `Operater2026!` | obrađuje porudžbine u `/admin/` i preko API-ja, menja lager |
| Administrator | `administrator` | `Admin2026!` | sve + izveštaji (`/izvestaji/`), katalog, korisnici, podešavanja |
| Superuser | `admin` | iz `.env` (`DJANGO_SUPERUSER_PASSWORD`) | Django superuser (uloga administrator) |

Administrator i superuser posle lozinke unose i **kod iz aplikacije za autentifikaciju** (2FA, vidi niže).
Pri prvoj prijavi sajt sam prikaže QR kod za podešavanje.

Test kartice: `4242 4242 4242 4242` (uspešna), `4000 0000 0000 0002` (odbijena),
`4000 0000 0000 9995` (nedovoljno sredstava); bilo koji budući datum i CVV od 3 cifre.

### Važne adrese

| Adresa | Šta je |
|---|---|
| `/api/docs/` | Swagger UI (OpenAPI dokumentacija, dugme *Authorize*: `Token <token>`) |
| `/api/schema/` | OpenAPI 3 šema (YAML) |
| `/izvestaji/` | izveštaji za menadžment, filter po datumu (administrator) |
| `/nalog/` | moj nalog: uloga, lični podaci, izvoz, brisanje naloga |
| `/admin/` | administracija (operater i administrator) |

Dokumentacija: [docs/PROCES.md](docs/PROCES.md) (stanja, prelazi, uloge, API),
[docs/LICNI_PODACI.md](docs/LICNI_PODACI.md) (popis ličnih podataka, svrha, brisanje).

## Pokrivenost obaveznog jezgra (F2 – MVP)

| Zahtev | Gde je |
|---|---|
| Korisnici i 3 uloge | `accounts/roles.py` (kupac, operater, administrator), grupe i dozvole |
| Transakcioni proces sa stanjima | `orders/models.py` (`TRANSITIONS`), `orders/services.py` (`TRANSITION_ROLES`) |
| Simulirano plaćanje + neuspešna transakcija + povraćaj novca | `orders/payments.py`, model `Payment` (uplata / povraćaj), `/porudzbine/<id>/placanje/` |
| Izveštaji sa filtrom po datumu | `orders/reports.py`, `/izvestaji/`, `/api/izvestaji/...` |
| REST API, OpenAPI, autorizacija po ulogama | `api/` (DRF + drf-spectacular, token autentifikacija) |
| Testovi | `orders/test_process.py` (jedinični), `api/tests.py` (integracioni API), ostali – `make test` |
| Bezbednosni minimum | heš lozinki, ORM (bez sirovog SQL-a), auto-escape šablona, validacija, blokada prijave, throttling API-ja, bezbednosna HTTP zaglavlja (CSP i dr.), tajne van repozitorijuma |
| Lični podaci | `accounts/privacy.py`, `docs/LICNI_PODACI.md`, izvoz i brisanje naloga |
| Deploy jednom komandom | `make up` (ili `cp .env.example .env && docker compose up --build`) |

## Korišćenje AI alata

AI asistent (Claude) korišćen je kao pomoć pri dopuni MVP-a: uloge, stanja porudžbine, povraćaj novca, bezbednosna zaglavlja, simulirano
plaćanje, izveštaji, REST API, testovi i dokumentacija. Autorka je pregledala sav kod i odgovorna je za njega.

Kompletna online prodavnica napravljena za Ubuntu/Linux, koja se pokreće u Docker kontejnerima,
lokalno i na AWS-u.

## Šta prodavnica ima

- Katalog sa kategorijama, pretragom i paginacijom
- Stranica proizvoda sa stanjem na lageru i srodnim proizvodima
- Korpa u sesiji (radi i bez naloga)
- Poručivanje sa plaćanjem pouzećem ili karticom (simulacija); lager se umanjuje u transakciji sa zaključavanjem
  reda, pa dve istovremene porudžbine ne mogu prodati isti komad
- Cena pri poručivanju uvek se uzima iz baze; ako se promenila dok je proizvod bio u korpi, kupac to vidi
- Dostava sa cenom i pragom za besplatnu dostavu (podešava se u adminu)
- Mejlovi: potvrda kupcu, obaveštenje vlasniku o novoj porudžbini, mejl kupcu pri promeni statusa
- Otkazana ili obrisana porudžbina vraća robu na lager; vraćanje otkazane u rad ponovo je uzima
- Stranice Uslovi kupovine, Privatnost, Dostava i plaćanje, Kontakt (menjaju se u adminu) i podaci o prodavcu
- Obavezno prihvatanje uslova pri poručivanju, sa zabeleženim vremenom
- Zaštita prijave (sajt i admin): posle 5 pogrešnih lozinki blokada na 15 minuta
- Registracija, prijava, „Moje porudžbine”
- Admin u bojama prodavnice, sa grupnim akcijama za status porudžbina
- sitemap.xml i robots.txt za pretraživače; fontovi sa sopstvenog servera (bez Google Fonts)
- Health-check `/health/` za AWS i Docker
- GitHub Actions: testovi na PostgreSQL-u, Semgrep i Docker build pri svakom `git push`

## Tehnologije i zašto

| Deo | Izbor | Razlog |
|---|---|---|
| Backend | Django 5.1 (Python 3.12) | Gotov admin, autentifikacija, ORM, bezbednost (CSRF, XSS) |
| Baza | PostgreSQL 16 | Transakcije i integritet podataka su ključni za porudžbine i lager; AWS RDS ga podržava direktno |
| App server | Gunicorn | Standard za Python u produkciji |
| Web server | Nginx | Statički fajlovi, slike, proxy, HTTPS |
| Kontejneri | Docker + Docker Compose | Isto okruženje lokalno i na serveru |

## Struktura

```
prodavnica/
├── config/                 # podešavanja, URL-ovi, WSGI
├── shop/                   # kategorije, proizvodi, komanda `seed`, testovi
├── cart/                   # korpa (sesija)
├── orders/                 # porudžbine i checkout
├── accounts/               # registracija/prijava, uloge, lični podaci (izvoz, brisanje)
├── api/                    # REST API (DRF), Swagger, integracioni testovi
├── templates/  static/     # HTML i CSS
├── nginx/                  # Nginx konfiguracija (HTTP i HTTPS primer)
├── scripts/install-docker-ubuntu.sh
├── Dockerfile  entrypoint.sh
├── docker-compose.yml       # lokalni razvoj
├── docker-compose.prod.yml  # produkcija (Nginx + Gunicorn)
├── render.yaml             # besplatno pokretanje na Render-u (Blueprint)
├── Makefile                 # prečice: make help
└── docs/AWS.md              # vodič za AWS
```

## Lokalno pokretanje na Ubuntu/Linux

### 1. Instaliraj Docker (jednom)

```bash
./scripts/install-docker-ubuntu.sh
newgrp docker          # ili se odjavi i ponovo prijavi
docker --version && docker compose version
```

### 2. Pokreni prodavnicu

```bash
make up                # pravi .env, gradi image, diže bazu i aplikaciju
```

Otvori:
- Prodavnica: http://localhost:8000
- Admin: http://localhost:8000/admin (korisnik i lozinka iz `.env`: `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD`)

Probni proizvodi se ubacuju automatski (`SEED_DATA=1`).

### Česte komande

```bash
make logs       # logovi
make migrate    # posle izmene modela
make test       # testovi
make psql       # PostgreSQL konzola
make shell      # Django shell
make down       # zaustavi
```

Bez `make`-a: `docker compose up --build -d`, `docker compose logs -f web`, itd.

### Brzo pokretanje bez Dockera (samo za probu)

Ako `POSTGRES_HOST` nije postavljen, projekat koristi SQLite:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate && python manage.py seed && python manage.py createsuperuser
python manage.py runserver
```

## Produkcija na sopstvenom Linux serveru

```bash
cp .env.example .env    # podesi DJANGO_DEBUG=0, domen, jake lozinke
make prod-up            # Nginx na portu 80 + Gunicorn + PostgreSQL
```

## Slike proizvoda

```bash
make images          # preuzmi slike za proizvode koji ih nemaju
make images-force    # ponovo preuzmi sve (zamenjuje postojeće)
```

Komanda `fetch_images` preuzima fotografije sa Wikimedia Commons, i to samo one pod slobodnim
licencama (CC0, javno dobro, CC BY, CC BY-SA). Slike sa NC/ND licencama preskače. Svaku sliku
seče na 800×1000 piksela, u oblik kartice, i uz nju zapisuje autora, licencu i link do izvora.
Zasluge se prikazuju ispod slike na stranici proizvoda i na stranici `/zasluge/`, što licence
CC BY i CC BY-SA zahtevaju.

Za ajvar, pinđur, kajmak i peglanu kobasicu odabrane su konkretne fotografije. Za ostale proizvode
komanda pretražuje Commons po ključnim rečima, pa proveri rezultat i po potrebi zameni sliku u
adminu. Kada otpremiš svoju fotografiju, obriši polja za zasluge.

Kada je `FETCH_IMAGES=1` u `.env`, slike se preuzimaju automatski pri pokretanju.

## E-pošta

Lokalno se mejlovi ne šalju, nego se ispisuju u log. Napravi probnu porudžbinu i pogledaj `make logs`.
Probni mejl: `make test-email TO=tvoj@email.com`. Za pravo slanje na serveru vidi `docs/AWS.md`, korak 10.

## Podešavanja i stranice

U adminu, pod **Podešavanja i stranice**:
- **Podešavanja prodavnice:** podaci o prodavcu (prikazuju se u futeru i na stranicama), cena dostave,
  prag za besplatnu dostavu, rok isporuke i e-pošta za obaveštenja.
- **Stranice:** tekstovi stranica. Prazan red odvaja pasuse, red sa `## ` je podnaslov, a red sa `- ` stavka liste.

**Važno:** početni tekstovi uslova kupovine i politike privatnosti su nacrt. Pre otvaranja prodavnice
neka ih pregleda pravnik ili knjigovođa.

## Dvofaktorska prijava za administratore (2FA)

Uloga *administrator* (grupa „Administrator” ili superuser) posle lozinke mora da unese 6-cifreni kod
iz aplikacije za autentifikaciju (Google Authenticator, Microsoft Authenticator, Aegis…). Kod se pravi
po standardu TOTP (RFC 6238) i važi 30 sekundi, pa ukradena lozinka nije dovoljna. Kupci i operateri
se prijavljuju kao i do sada.

1. **Prva prijava:** posle lozinke sajt otvori `/nalog/2fa/podesi/` sa QR kodom. Skenirajte ga u aplikaciji
   i upišite prikazani kod. Dobićete **8 rezervnih kodova** (svaki važi jednom) – sačuvajte ih.
2. **Svaka sledeća prijava:** lozinka, pa kod na `/nalog/2fa/`.
3. **Dok kod nije unet**, administrator ne može da otvori admin, izveštaje ni API preko sesije.
4. **API:** `POST /api/auth/token/` za administratora traži i polje `otp`; tokeni izdati pre uključivanja
   2FA se brišu, a token administratora bez 2FA se ne prihvata.
5. **Pogrešni kodovi** se usporavaju (svaka greška produžava čekanje), a isti kod ne može dvaput.
6. **Izgubljen telefon:** prijavite se rezervnim kodom. Ako ni njih nemate, drugi administrator u
   `/admin/` (*OTP_TOTP → TOTP devices*) obriše vaš uređaj, pa sledeća prijava ponovo prikaže QR kod.

Kod: `accounts/twofactor.py` (middleware i stranice), `api/authentication.py`, testovi u `accounts/tests.py`.

## Automatske provere na GitHub-u

`.github/workflows/ci.yml` se pokreće pri svakom `git push` na `main` i pri svakom pull request-u:
testovi na PostgreSQL-u 16, provera migracija, Semgrep i Docker build. Rezultat se vidi na GitHub-u,
na kartici **Actions**.

## Bezbednosna provera koda (Semgrep)

```bash
make semgrep          # pravila iz .semgrep.yml + zvanični skupovi p/django, p/python, p/dockerfile, p/secrets
make semgrep-local    # samo pravila projekta
```

`.semgrep.yml` sadrži pravila specifična za prodavnicu: cena iz zahteva korisnika, porudžbina bez
provere vlasnika (IDOR), `select_for_update` van transakcije, izmena lagera bez `F()` izraza,
kao i opšta Django pravila (SQL injection, XSS u šablonima, CSRF, open redirect, DEBUG, tajni ključevi)
i Docker pravila (javno otvoren port baze, lozinke u compose fajlu).
Svesno prihvaćen nalaz se utišava komentarom `# nosemgrep: id-pravila` uz objašnjenje.
Komanda vraća grešku ako nađe problem, pa može da se koristi i u CI-ju.

## Provera Docker image-a (Trivy)

```bash
make trivy           # sve ispod
make trivy-config    # Dockerfile i compose po bezbednosnim pravilima + tajni ključevi u kodu
make trivy-image     # poznati propusti (CVE) u Linux paketima i Python bibliotekama image-a
```

Trivy radi kroz Docker (`aquasec/trivy:0.76.0`), bez instalacije. Prvo pokretanje preuzima bazu poznatih
propusta (oko 1 minut), a ona se čuva u `~/.cache/trivy`. Prijavljuju se samo propusti HIGH i CRITICAL
za koje već postoji ispravka (`--ignore-unfixed`), dakle samo ono što stvarno može da se popravi.

Ako Trivy nađe propust:
- u Linux paketu: `docker compose build --pull web` povlači najnoviji `python:3.12-slim` sa zakrpama;
- u Python biblioteci: podigni verziju u `requirements.txt` na onu koju Trivy navodi kao „Fixed Version”,
  pa pokreni `make test`;
- ako svesno prihvataš rizik: upiši ID u `.trivyignore`, sa razlogom.

Isto se pokreće automatski na GitHub-u, u poslu „docker”.

## Automatsko ažuriranje zavisnosti (Dependabot)

`.github/dependabot.yml` jednom nedeljno proverava Python biblioteke i Docker image, a jednom mesečno
GitHub Actions. Kada izađe nova verzija, Dependabot otvara pull request. Ako su provere na njemu zelene,
spoji ga (Merge). Uključi i bezbednosna upozorenja: na GitHub-u, u repozitorijumu → **Settings** →
**Code security** → uključi **Dependabot alerts** i **Dependabot security updates**.

## Postavljanje na internet

- **Besplatno, za demonstraciju:** Render, preko `render.yaml` – vodič **[docs/RENDER.md](docs/RENDER.md)**.
- **Sopstveni server (AWS EC2 ili bilo koji Linux):** vodič **[docs/AWS.md](docs/AWS.md)**.

## Šta dodati dalje

- Online plaćanje karticom (npr. Stripe ili lokalni procesor kartica)
- Slanje e-pošte kupcu posle porudžbine (AWS SES)
- Slike na S3 (`django-storages`) kada imaš više servera
