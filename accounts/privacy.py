"""
Zaštita podataka o ličnosti (ZZPL / GDPR): izvoz podataka i brisanje naloga.

Pravilo brisanja:
- nalog (korisničko ime, ime, prezime, e-pošta, lozinka-hash, token, sesije) briše se odmah;
- porudžbine koje nikad nisu realizovane (otkazane) anonimizuju se odmah;
- realizovane porudžbine se odvajaju od naloga, a podaci za isporuku na njima čuvaju se samo
  koliko traže računovodstveni propisi (rok čuvanja), posle čega se anonimizuju;
- brisanje nije moguće dok postoji porudžbina u toku (kreirana, plaćena, poslata, povraćaj).
"""
from django.db import transaction

from orders.models import Order

ACTIVE = {Order.Status.NEW, Order.Status.PAID, Order.Status.CONFIRMED, Order.Status.SHIPPED,
          Order.Status.RETURN_REQUESTED}
ANON = {"first_name": "Obrisan", "last_name": "korisnik", "email": "obrisan@anonimno.invalid",
        "phone": "-", "address": "-", "postal_code": "-", "city": "-", "note": ""}

PERSONAL_DATA = [
    # (podatak, gde se čuva, svrha, pravni osnov)
    ("Korisničko ime, ime, prezime, e-pošta", "Nalog (auth_user)", "Prijava i komunikacija sa kupcem",
     "Ugovor (čl. 12 st. 1 tač. 2 ZZPL)"),
    ("Heš lozinke (PBKDF2)", "Nalog", "Autentifikacija; lozinka se ne čuva u čitljivom obliku", "Ugovor"),
    ("Ime, prezime, telefon, adresa, poštanski broj, mesto", "Porudžbina", "Isporuka robe i kontakt kurira",
     "Ugovor"),
    ("E-pošta na porudžbini", "Porudžbina", "Potvrda porudžbine i obaveštenja o stanju", "Ugovor"),
    ("Napomena kupca", "Porudžbina", "Uputstvo za isporuku", "Ugovor"),
    ("Poslednje 4 cifre kartice, ishod transakcije", "Uplata", "Evidencija plaćanja i reklamacije",
     "Zakonska obaveza / ugovor"),
    ("Vreme prihvatanja uslova kupovine", "Porudžbina", "Dokaz o saglasnosti sa uslovima", "Zakonska obaveza"),
    ("IP adresa (heš, privremeno 15 min)", "Keš", "Zaštita od pogađanja lozinke", "Legitimni interes"),
    ("Sesija (korpa, prijava)", "Kolačić sesije", "Rad korpe i prijave", "Neophodno za uslugu"),
]


def export_user_data(user):
    orders = Order.objects.filter(user=user).prefetch_related("items__product", "payments", "history")
    return {
        "nalog": {"korisnicko_ime": user.username, "ime": user.first_name, "prezime": user.last_name,
                  "email": user.email, "registrovan": user.date_joined.isoformat(),
                  "poslednja_prijava": user.last_login.isoformat() if user.last_login else None},
        "porudzbine": [{
            "id": o.id, "stanje": o.status, "kreirana": o.created.isoformat(),
            "ime": o.first_name, "prezime": o.last_name, "email": o.email, "telefon": o.phone,
            "adresa": o.address, "postanski_broj": o.postal_code, "mesto": o.city, "napomena": o.note,
            "nacin_placanja": o.payment_method, "ukupno": str(o.get_total_cost()),
            "stavke": [{"proizvod": i.product.name, "kolicina": i.quantity, "cena": str(i.price)} for i in o.items.all()],
            "uplate": [{"vrsta": p.kind, "nacin": p.method, "iznos": str(p.amount), "ishod": p.status, "kartica_poslednje_4": p.card_last4,
                        "vreme": p.created.isoformat()} for p in o.payments.all()],
        } for o in orders],
    }


class DeletionBlocked(Exception):
    pass


def delete_account(user):
    active = Order.objects.filter(user=user, status__in=ACTIVE)
    if active.exists():
        ids = ", ".join(f"#{o.id}" for o in active)
        raise DeletionBlocked(f"Nalog ne može da se obriše dok su porudžbine u toku ({ids}). "
                              f"Sačekajte isporuku ili otkažite porudžbinu.")
    with transaction.atomic():
        Order.objects.filter(user=user, status=Order.Status.CANCELLED).update(**ANON)
        Order.objects.filter(user=user).update(user=None)
        user.delete()  # briše i token (CASCADE); sesije se brišu odjavom
