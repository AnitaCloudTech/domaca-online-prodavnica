"""
Simulirani procesor platnih kartica (bez stvarnog platnog sistema).

Test kartice (bilo koji budući datum isteka i bilo koji CVV od 3 cifre):
    4242 4242 4242 4242  → uspešna uplata
    4000 0000 0000 0002  → odbijena: kartica odbijena od banke
    4000 0000 0000 9995  → odbijena: nedovoljno sredstava
    4000 0000 0000 0069  → odbijena: kartica je istekla
Svaki drugi broj koji prolazi Luhn proveru smatra se uspešnim.

Broj kartice i CVV se nikad ne čuvaju, ni u bazi ni u logu: pamte se samo poslednje 4 cifre.
"""
import uuid
from dataclasses import dataclass

from django.utils import timezone

DECLINED_CARDS = {
    "4000000000000002": "Kartica je odbijena od strane banke.",
    "4000000000009995": "Nedovoljno sredstava na računu.",
    "4000000000000069": "Kartica je istekla.",
}


@dataclass
class PaymentResult:
    success: bool
    last4: str
    reason: str = ""
    transaction_id: str = ""


class CardDataError(ValueError):
    """Neispravno unet broj kartice, datum ili CVV (zahtev se ni ne šalje „banci”)."""


def luhn_ok(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def normalize_card(number: str) -> str:
    digits = "".join(ch for ch in str(number) if ch.isdigit())
    if not 13 <= len(digits) <= 19 or not luhn_ok(digits):
        raise CardDataError("Broj kartice nije ispravan.")
    return digits


def validate_card(number, exp_month, exp_year, cvv, today=None):
    digits = normalize_card(number)
    try:
        month, year = int(exp_month), int(exp_year)
    except (TypeError, ValueError):
        raise CardDataError("Datum isteka nije ispravan.")
    if year < 100:
        year += 2000
    if not 1 <= month <= 12:
        raise CardDataError("Mesec isteka mora biti od 1 do 12.")
    today = today or timezone.localdate()
    if (year, month) < (today.year, today.month):
        raise CardDataError("Kartica je istekla.")
    if not (str(cvv).isdigit() and len(str(cvv)) in (3, 4)):
        raise CardDataError("CVV mora imati 3 ili 4 cifre.")
    return digits


def charge(number, exp_month, exp_year, cvv, amount) -> PaymentResult:
    """Simulira zahtev banci. Vraća rezultat; ne baca izuzetak za odbijenu karticu."""
    digits = validate_card(number, exp_month, exp_year, cvv)
    last4 = digits[-4:]
    if amount <= 0:
        return PaymentResult(False, last4, "Iznos mora biti veći od nule.")
    reason = DECLINED_CARDS.get(digits)
    if reason:
        return PaymentResult(False, last4, reason)
    return PaymentResult(True, last4, transaction_id="SIM-" + uuid.uuid4().hex[:16].upper())
