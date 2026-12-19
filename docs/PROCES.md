# Glavni poslovni proces: porudžbina

```
                ┌──────────── uspešno plaćanje karticom ───────────┐
                │                                                   ▼
  KREIRANA ──(operater: pouzeće)──► POTVRĐENA ──► POSLATA ──► ISPORUČENA ──► ZATVORENA
     │                                  │              ▲            │
     │                         PLAĆENA ─┼──────────────┘            │ (kupac, ≤14 dana)
     ▼                                  ▼                           ▼
  OTKAZANA ◄────────────────────────────┘              ZATRAŽEN POVRAĆAJ ──► VRAĆENA ──► ZATVORENA
     │  (admin vraća u rad: → kreirana / potvrđena)            │ (odbijen) → isporučena
```

Dozvoljeni prelazi su u `Order.TRANSITIONS` (`orders/models.py`). Svaki drugi prelaz se odbija
(`ValidationError`, u API-ju **409 Conflict**), i to i iz koda, i iz admina, i iz API-ja.

## Ko sme koji prelaz (`orders/services.py → TRANSITION_ROLES`)

| Prelaz | Kupac | Operater | Administrator |
|---|---|---|---|
| kreirana → plaćena | samo kroz uspešno plaćanje | – | – |
| kreirana → potvrđena (pouzeće) | – | ✓ | ✓ |
| kreirana → otkazana | ✓ (svoju) | ✓ | ✓ |
| plaćena/potvrđena → poslata | – | ✓ | ✓ |
| plaćena/potvrđena → otkazana | – | ✓ | ✓ |
| poslata → isporučena | – | ✓ | ✓ |
| isporučena → zatražen povraćaj | ✓ (svoju, ≤14 dana) | – | – |
| zatražen povraćaj → vraćena / isporučena | – | ✓ | ✓ |
| isporučena / vraćena → zatvorena | – | ✓ | ✓ |
| otkazana → kreirana / potvrđena | – | – | ✓ |

Nedozvoljena uloga → **403 Forbidden**.

## Lager, uplate i istorija

- Lager se umanjuje pri kreiranju (`SELECT … FOR UPDATE`), vraća se pri prelazu u *otkazana* ili *vraćena*.
- Plaćanje karticom je simulirano (`orders/payments.py`): Luhn provera, test kartice za uspeh i
  odbijanje; neuspešna transakcija se beleži, porudžbina ostaje *kreirana* i kupac može ponovo.
- Pouzeće: uplata se automatski beleži kada operater označi porudžbinu kao *isporučenu*.
- **Povraćaj novca:** pri prelazu u *otkazana* (npr. plaćena pa otkazana) ili *vraćena* automatski se
  beleži transakcija vrste „Povraćaj novca” na neto plaćeni iznos, istim načinom plaćanja
  (`Payment.kind = refund`, `SIM-R-…`). Neplaćena porudžbina nema povraćaj.
- Svaka promena stanja upisuje se u `OrderStatusChange` (staro/novo stanje, ko, kada, napomena).

## Bezbednosna zaglavlja

Svaki odgovor nosi `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: same-origin`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`; kolačići su `HttpOnly`
i `SameSite=Lax`, a iza HTTPS-a i `Secure` uz HSTS (`core/middleware.py`, `config/settings.py`).

## REST API (Swagger: `/api/docs/`, OpenAPI: `/api/schema/`)

| Metoda i putanja | Uloga | Opis |
|---|---|---|
| `POST /api/auth/registracija/` | javno | registracija kupca, vraća token |
| `POST /api/auth/token/` | javno | prijava (blokada posle 5 grešaka) |
| `GET/DELETE /api/auth/ja/` | prijavljen | podaci o meni / brisanje naloga |
| `GET /api/auth/ja/podaci/` | prijavljen | izvoz ličnih podataka |
| `GET /api/kategorije/`, `GET /api/proizvodi/` | javno | katalog (`?q=`, `?kategorija=`) |
| `PATCH /api/proizvodi/{id}/` | operater (lager), admin | izmena |
| `POST/PUT/DELETE /api/proizvodi/` | administrator | upravljanje katalogom |
| `GET /api/porudzbine/` | kupac (svoje), operater, admin | lista (`?status=`) |
| `POST /api/porudzbine/` | kupac | nova porudžbina |
| `POST /api/porudzbine/{id}/placanje/` | kupac (vlasnik) | simulirano plaćanje: 201 / 402 (povraćaji se vide u `payments`, `kind: refund`) |
| `POST /api/porudzbine/{id}/status/` | po tabeli iznad | promena stanja: 200 / 403 / 409 |
| `GET /api/izvestaji/{promet,kupci,proizvodi,placanja}/?od=&do=` | administrator | izveštaji |
