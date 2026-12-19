# Zaštita podataka o ličnosti

Aplikacija obrađuje samo podatke koji su potrebni za prodaju i isporuku.

| Podatak | Gde se čuva | Svrha obrade | Pravni osnov | Rok čuvanja |
|---|---|---|---|---|
| Korisničko ime, ime, prezime, e-pošta | Nalog (`auth_user`) | Prijava, komunikacija | Ugovor | Dok postoji nalog |
| Heš lozinke (PBKDF2-SHA256) | Nalog | Autentifikacija (lozinka se ne čuva čitljivo) | Ugovor | Dok postoji nalog |
| Ime, prezime, telefon, adresa, poštanski broj, mesto | Porudžbina | Isporuka, kontakt kurira | Ugovor | Računovodstveni rok za realizovane porudžbine |
| E-pošta na porudžbini | Porudžbina | Potvrda i obaveštenja o stanju | Ugovor | Isto |
| Napomena kupca | Porudžbina | Uputstvo za isporuku | Ugovor | Isto |
| Poslednje 4 cifre kartice, ishod transakcije | Uplata | Evidencija plaćanja, reklamacije | Zakonska obaveza | Isto |
| Vreme prihvatanja uslova | Porudžbina | Dokaz saglasnosti | Zakonska obaveza | Isto |
| Heš IP adrese | Keš, 15 min | Zaštita od pogađanja lozinke | Legitimni interes | 15 minuta |
| Sesija (korpa, prijava) | Kolačić sesije | Rad korpe i prijave | Neophodno za uslugu | Do odjave / isteka |

**Ne čuvaju se:** pun broj kartice, CVV i datum isteka (simulator ih koristi samo za jedan zahtev).

**Ko ima pristup:** kupac samo svojim podacima; operater podacima za isporuku porudžbina; administrator svemu (uz evidenciju promena stanja: ko, kada, šta).

## Prava korisnika

- **Pristup i prenosivost:** `Nalog → Preuzmi moje podatke` (JSON) ili `GET /api/auth/ja/podaci/`.
- **Brisanje naloga:** `Nalog → Trajno obriši nalog` (uz lozinku) ili `DELETE /api/auth/ja/`.
  - nalog, token i sesije brišu se odmah;
  - otkazane porudžbine se anonimizuju;
  - realizovane porudžbine se odvajaju od naloga i čuvaju samo koliko to traže propisi;
  - brisanje nije moguće dok je neka porudžbina u toku (odgovor 409), da se ne bi izgubila isporuka ili povraćaj novca.
