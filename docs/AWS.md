# Pokretanje na AWS-u

Ovaj vodič prolazi dve varijante:

- **Varijanta A (preporuka za početak):** jedan EC2 server sa Ubuntu-om, na kome Docker Compose
  pokreće Nginx, aplikaciju i PostgreSQL. Najjeftinije i najjednostavnije.
- **Varijanta B (ozbiljnija produkcija):** aplikacija na EC2, a baza na **Amazon RDS for PostgreSQL**
  (automatski backup, zakrpe, lakše skaliranje).

Cene i nazivi u AWS konzoli se menjaju, pa pre pokretanja proveri trenutne cene u
[AWS Pricing Calculator](https://calculator.aws/) za svoj region.
Za Srbiju je najbliži region **Europe (Frankfurt) – eu-central-1**.

---

## Korak 0 – Priprema AWS naloga

1. Napravi nalog na https://aws.amazon.com.
2. Uključi **MFA** za root nalog (IAM → Security credentials).
3. Napravi IAM korisnika za svakodnevni rad (ne koristi root).
4. Podesi **Budget** alarm (Billing → Budgets), npr. 10 USD mesečno, da ne bude iznenađenja.

## Korak 1 – Pokreni EC2 instancu

EC2 → **Launch instance**:

| Polje | Vrednost |
|---|---|
| Name | `prodavnica` |
| AMI | **Ubuntu Server 24.04 LTS** (64-bit x86) |
| Instance type | `t3.small` (2 GB RAM) – `t3.micro` (1 GB) je moguć, ali build može biti spor |
| Key pair | napravi novi, preuzmi `.pem` fajl |
| Storage | 20 GB gp3 |

**Network settings → Security group** (pravila za dolazni saobraćaj):

| Tip | Port | Izvor |
|---|---|---|
| SSH | 22 | **My IP** (samo tvoja adresa) |
| HTTP | 80 | 0.0.0.0/0 |
| HTTPS | 443 | 0.0.0.0/0 |

Klikni **Launch instance**.

## Korak 2 – Statička IP adresa (Elastic IP)

EC2 → Elastic IPs → **Allocate** → zatim **Associate** sa instancom `prodavnica`.
Bez ovoga se javna IP adresa menja pri svakom restartu.

## Korak 3 – Poveži se na server

Sa svog Ubuntu računara:

```bash
chmod 400 ~/Downloads/prodavnica-key.pem
ssh -i ~/Downloads/prodavnica-key.pem ubuntu@TVOJA_ELASTIC_IP
```

## Korak 4 – Instaliraj Docker i prebaci projekat

Na serveru:

```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y git make
```

Prebaci projekat. Preporuka je preko GitHub-a. Pošto je repozitorijum privatan, server dobija
sopstveni ključ samo za čitanje (deploy key):

```bash
ssh-keygen -t ed25519 -C "prodavnica-server" -f ~/.ssh/github_deploy -N ""
cat ~/.ssh/github_deploy.pub
```

Kopiraj ispisani red. Na GitHub-u otvori repozitorijum → **Settings** → **Deploy keys** → **Add deploy key**,
nalepi ključ, nazovi ga `aws-server` i **ne** uključuj „Allow write access”. Zatim na serveru:

```bash
cat >> ~/.ssh/config <<'CFG'
Host github.com
  IdentityFile ~/.ssh/github_deploy
  IdentitiesOnly yes
CFG
ssh -T git@github.com            # odgovori "yes"; treba da piše da je autentifikacija uspela
git clone git@github.com:AnitaCloudTech/domaca-online-prodavnica.git prodavnica
cd prodavnica
```

ili sa svog računara preko `scp`:

```bash
# na TVOM računaru:
scp -i ~/Downloads/prodavnica-key.pem prodavnica.zip ubuntu@TVOJA_ELASTIC_IP:~
# na SERVERU:
sudo apt-get install -y unzip && unzip prodavnica.zip && cd prodavnica
```

Zatim:

```bash
./scripts/install-docker-ubuntu.sh
newgrp docker
```

## Korak 5 – Podesi `.env` za produkciju

```bash
make env          # pravi .env sa nasumičnim SECRET_KEY
nano .env
```

Izmeni:

```ini
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=TVOJA_ELASTIC_IP,primer.rs,www.primer.rs
DJANGO_CSRF_TRUSTED_ORIGINS=http://TVOJA_ELASTIC_IP,https://primer.rs,https://www.primer.rs
POSTGRES_PASSWORD=dugacka-jaka-lozinka
DJANGO_SUPERUSER_PASSWORD=druga-jaka-lozinka
SEED_DATA=0
SEED_DEMO=0
FETCH_IMAGES=0
SHOP_OWNER_EMAIL=tvoj@email.com
```

- `SEED_DATA=1` samo ako želiš probne proizvode.
- `SEED_DEMO` **mora biti 0**: demo nalozi (kupac, operater, administrator) imaju lozinke objavljene u
  README-u. Aplikacija ih ionako ne pravi kad je `DJANGO_DEBUG=0`, ali ne oslanjaj se samo na to.
- `FETCH_IMAGES=1` samo uz probne proizvode; inače bi tražio slike za tvoje proizvode po nazivu.
- Komentare piši u posebnom redu, ne posle vrednosti: `SEED_DATA=0  # komentar` se ne čita kao `0`.

Podešavanja za slanje mejlova dodaješ u koraku 10.

Jaku lozinku možeš generisati sa `openssl rand -base64 24`.

## Korak 6A – Pokretanje (baza u kontejneru)

```bash
make prod-up
docker compose -f docker-compose.prod.yml ps
curl http://localhost/health/      # treba: {"status": "ok"}
```

Otvori `http://TVOJA_ELASTIC_IP` u pretraživaču. Admin je na `/admin`.

Podaci baze žive u Docker volume-u `pgdata` i preživljavaju restart.

**Automatski backup svake noći** (`crontab -e` na serveru):

```cron
0 3 * * * cd /home/ubuntu/prodavnica && make backup >> backups/cron.log 2>&1
```

Backup fajlove povremeno kopiraj van servera (npr. na S3: `aws s3 cp backups/ s3://tvoj-bucket/ --recursive`).

## Korak 6B – Pokretanje sa Amazon RDS (umesto 6A)

1. **RDS → Create database**
   - Engine: **PostgreSQL** (verzija 16)
   - Template: *Free tier* ili *Dev/Test*
   - DB instance identifier: `prodavnica-db`
   - Master username: `prodavnica`, jaka lozinka
   - Instance: `db.t4g.micro`
   - Storage: 20 GB gp3
   - Connectivity: **Connect to an EC2 compute resource** → izaberi `prodavnica`
     (AWS sam podesi security grupe tako da bazi može da pristupi samo tvoj server)
   - Public access: **No**
   - Additional configuration → Initial database name: `prodavnica`
   - Backup retention: 7 dana
2. Sačekaj da status bude *Available*, kopiraj **Endpoint**.
3. U `.env` na serveru:

   ```ini
   POSTGRES_HOST=prodavnica-db.xxxxxxxx.eu-central-1.rds.amazonaws.com
   POSTGRES_DB=prodavnica
   POSTGRES_USER=prodavnica
   POSTGRES_PASSWORD=lozinka-iz-rds-a
   ```

4. Pokreni bez lokalne baze:

   ```bash
   make prod-up-rds
   ```

Migracije se izvršavaju automatski pri pokretanju kontejnera. Backup baze radi RDS sam.

## Korak 7 – Domen

Kod svog registra domena (ili u **Route 53**) dodaj DNS zapise:

| Tip | Ime | Vrednost |
|---|---|---|
| A | `@` | TVOJA_ELASTIC_IP |
| A | `www` | TVOJA_ELASTIC_IP |

Provera: `dig +short primer.rs` treba da vrati tvoju IP adresu.

## Korak 8 – HTTPS (besplatni Let's Encrypt sertifikat)

Na serveru, zameni `primer.rs` svojim domenom:

```bash
# 1. Privremeno zaustavi Nginx da port 80 bude slobodan
docker compose -f docker-compose.prod.yml stop nginx

# 2. Dobij sertifikat
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d primer.rs -d www.primer.rs \
  --agree-tos -m tvoj@email.com --non-interactive

# 3. Uključi HTTPS konfiguraciju
cp nginx/ssl.conf.example nginx/default.conf
sed -i 's/primer.rs/TVOJ-DOMEN.rs/g' nginx/default.conf
```

U `docker-compose.prod.yml`, kod servisa `nginx`, dodaj port i sertifikate:

```yaml
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
      - static:/static:ro
      - media:/media:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
      - /var/www/certbot:/var/www/certbot:ro
```

U `.env` postavi `DJANGO_SECURE_COOKIES=1`, pa:

```bash
sudo mkdir -p /var/www/certbot
make prod-up            # ili make prod-up-rds
```

**Automatsko obnavljanje** (sertifikat važi 90 dana) – `sudo crontab -e`:

```cron
0 4 * * 1 certbot renew --webroot -w /var/www/certbot --quiet && docker restart $(docker ps -qf name=nginx)
```

## Korak 9 – Ažuriranje aplikacije

```bash
cd ~/prodavnica
git pull
make prod-up            # ili make prod-up-rds; rebuild + migracije automatski
docker image prune -f   # očisti stare image-e
```

## Korak 10 – Slanje mejlova (Amazon SES)

Prodavnica šalje potvrdu kupcu, obaveštenje tebi o novoj porudžbini i mejl kupcu kada promeniš status.
Dok ovo ne podesiš, mejlovi se samo ispisuju u log (`make prod-logs`) i ne stižu nikome.

1. AWS konzola → **Amazon SES** (region Frankfurt, eu-central-1) → **Identities** → **Create identity**.
   - Ako imaš domen: izaberi **Domain**, upiši `primer.rs` i dodaj DNS zapise (DKIM) koje SES prikaže
     kod registra domena. Tada možeš slati sa bilo koje adrese na tom domenu, npr. `prodavnica@primer.rs`.
   - Bez domena: izaberi **Email address** i potvrdi link koji stigne na tu adresu.
2. **Važno – sandbox:** novi SES nalog šalje mejlove samo na potvrđene adrese. Da bi mejlovi stizali
   kupcima, zatraži izlazak iz sandbox-a: SES → **Account dashboard** → **Request production access**.
   Opiši da šalješ samo transakcione mejlove (potvrde porudžbina). Odobrenje obično traje do jednog dana.
3. SES → **SMTP settings** → **Create SMTP credentials**. Sačuvaj korisničko ime i lozinku, jer se lozinka
   prikazuje samo jednom.
4. U `.env` na serveru:

   ```ini
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST=email-smtp.eu-central-1.amazonaws.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=1
   EMAIL_HOST_USER=SMTP-korisnicko-ime-iz-SES-a
   EMAIL_HOST_PASSWORD=SMTP-lozinka-iz-SES-a
   DEFAULT_FROM_EMAIL=Domaća radnja <prodavnica@primer.rs>
   SHOP_OWNER_EMAIL=tvoj@email.com
   ```

   Adresa u `DEFAULT_FROM_EMAIL` mora biti potvrđena u SES-u (korak 1).
5. Restartuj i pošalji probni mejl:

   ```bash
   make prod-up
   docker compose -f docker-compose.prod.yml exec web python manage.py sendtestemail tvoj@email.com
   ```

Umesto SES-a može se koristiti bilo koji SMTP servis. Menjaju se samo vrednosti `EMAIL_*`.

## Korak 11 – Pre nego što pustiš prave kupce

U adminu (`/admin`):

- [ ] **Podešavanja prodavnice:** naziv prodavca, adresa, PIB, matični broj, kontakt e-pošta i telefon,
      cena dostave, prag za besplatnu dostavu i e-pošta za obaveštenja o porudžbinama.
- [ ] **Stranice:** pročitaj Uslove kupovine, Politiku privatnosti, Dostavu i plaćanje i Kontakt i prilagodi ih.
      Tekstovi su **nacrt**: pre otvaranja prodavnice neka ih pregleda pravnik ili knjigovođa.
- [ ] Obriši probne proizvode i unesi svoje, sa svojim fotografijama.
- [ ] Napravi jednu probnu porudžbinu i proveri da su stigla oba mejla, kupcu i tebi.
- [ ] Promeni status probne porudžbine u „Otkazana” i proveri da se roba vratila na lager.

## Nadzor i rešavanje problema

| Problem | Šta proveriti |
|---|---|
| Sajt se ne otvara | Security group ima port 80/443? `docker compose -f docker-compose.prod.yml ps` |
| `Bad Request (400)` | Domen/IP nije u `DJANGO_ALLOWED_HOSTS` |
| `CSRF verification failed` | Pun URL (sa `http://` ili `https://`) nije u `DJANGO_CSRF_TRUSTED_ORIGINS` |
| `502 Bad Gateway` | Aplikacija nije podignuta: `make prod-logs` |
| Ne povezuje se na RDS | RDS i EC2 su u istom VPC-u? Security grupa RDS-a dozvoljava port 5432 od EC2 grupe? |
| Mejlovi ne stižu | `make prod-logs` i potraži „Slanje mejla”. SES je u sandbox-u? Adresa pošiljaoca je potvrđena? |
| „Prijava je privremeno blokirana” | Posle 5 pogrešnih lozinki prijava se blokira na 15 minuta. Sačekaj, ili restartuj: `docker compose -f docker-compose.prod.yml exec web python manage.py shell -c "from django.core.cache import cache; cache.clear()"` |
| Build puca na t3.micro | Nedostaje RAM: dodaj swap (`sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`) |

Logovi: `make prod-logs`. CloudWatch alarm za CPU i status-check se podešava u EC2 → Monitoring.

## Bezbednosna lista pre puštanja u rad

- [ ] `DJANGO_DEBUG=0`
- [ ] `SEED_DEMO=0` i na serveru ne postoje nalozi `kupac`, `operater`, `administrator` (proveri u adminu → Korisnici)
- [ ] Jedinstven `DJANGO_SECRET_KEY` i jake lozinke u `.env`
- [ ] `.env` nije u Git-u (već je u `.gitignore`)
- [ ] SSH (port 22) dozvoljen samo sa tvoje IP adrese
- [ ] HTTPS uključen, `DJANGO_SECURE_COOKIES=1`
- [ ] Backup baze radi i testiran je povraćaj
- [ ] Budget alarm u AWS-u podešen

## Kasnije skaliranje

Kada jedan server postane premalo: slike na **S3** (`django-storages`), baza na **RDS**,
više EC2 instanci iza **Application Load Balancer**-a (sa besplatnim ACM sertifikatom),
ili prelazak na **ECS Fargate** sa image-om iz **ECR**. Dockerfile je već spreman za to.
