# Besplatno pokretanje na Render-u

Render pokreće aplikaciju iz `Dockerfile`-a i daje besplatnu PostgreSQL bazu. Sve je opisano u
`render.yaml` (Blueprint), pa se podešava u nekoliko klikova.

## Ograničenja besplatnog paketa (proveri aktuelna na render.com/docs/free)

- Web servis **se gasi posle 15 minuta bez posete**; prvo otvaranje posle toga traje oko minut.
- **Disk se briše** pri svakom gašenju i novom deploy-u. Zato se slike proizvoda pri pokretanju
  preuzimaju ponovo (`FETCH_IMAGES=1`), a sve ostalo je u bazi.
- Besplatna baza ima 1 GB i **ističe posle 30 dana** (plus 14 dana da je nadogradiš), pa se briše.
  Tada napravi novu: probni proizvodi se upisuju sami, a porudžbine i nalozi se gube.
- Nema SSH pristupa ni slanja mejlova preko SMTP portova, pa mejlovi idu samo u log.

Za demonstraciju i projekat je to dovoljno; za pravu prodavnicu treba plaćeni paket ili server (docs/AWS.md).

## Koraci

1. Kod mora biti na GitHub-u, sa fajlom `render.yaml` u korenu repozitorijuma.
2. Napravi nalog na https://render.com (najlakše „Sign in with GitHub”).
3. **New → Blueprint** → izaberi repozitorijum `domaca-online-prodavnica` → **Connect**.
4. Render prikaže bazu `prodavnica-db` i servis `domaca-radnja`, oba na planu *Free*.
   Za `DJANGO_SUPERUSER_PASSWORD` upiši jaku lozinku (`openssl rand -base64 24`) i sačuvaj je.
5. **Apply / Deploy Blueprint**. Prvi build traje 5–10 minuta (prati u *Logs*).
6. Kada piše *Live*, prodavnica je na `https://domaca-radnja.onrender.com` (ili sličnom imenu koje
   Render dodeli). Admin: `/admin/`, korisnik `admin` i lozinka iz koraka 4.

HTTPS je uključen automatski. Svaki `git push` na `main` pokreće novi deploy.

## Bezbednost

- `DJANGO_DEBUG=0`, a tajni ključ pravi Render (`generateValue`), nije u repozitorijumu.
- `SEED_DEMO=0`: demo nalozi sa javnim lozinkama se ne prave (aplikacija ih ionako preskače kad je DEBUG isključen).
  Test korisnike za demonstraciju napravi u adminu, sa svojim lozinkama.
- `DJANGO_CLIENT_IP_HEADER=True-Client-IP`: blokada prijave posle 5 grešaka radi po stvarnoj IP adresi
  kupca, koju postavlja Cloudflare ispred Render-a. `X-Forwarded-For` se namerno **ne** koristi, jer ga
  Render ne briše, nego samo dopisuje, pa bi napadač mogao da lažira IP i zaobiđe blokadu.

## Svoj domen (opciono, npr. besplatan poddomen sa ddns.rs)

Servis → **Settings → Custom Domains → Add**, upiši npr. `domaca-radnja.site.rs` i u DNS-u dodaj
CNAME zapis koji Render prikaže. Zatim u *Environment* dopiši domen u `DJANGO_ALLOWED_HOSTS`
(`.onrender.com,domaca-radnja.site.rs`) i `DJANGO_CSRF_TRUSTED_ORIGINS`
(`https://*.onrender.com,https://domaca-radnja.site.rs`).
