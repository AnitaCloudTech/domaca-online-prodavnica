"""
Poslovna logika porudžbine, zajednička za web stranice i REST API.

Glavni proces:  kreirana → plaćena / potvrđena → poslata → isporučena → zatvorena
                                         ↘ otkazana        ↘ zatražen povraćaj → vraćena → zatvorena
"""
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.roles import ADMINISTRATOR, KUPAC, OPERATER, role_of
from core.models import SiteSettings
from shop.models import Product

from . import payments
from .models import Order, OrderItem, Payment

S = Order.Status

# Ko sme da izvede koji prelaz (sistem = samo kroz plaćanje, ne ručno)
TRANSITION_ROLES = {
    (S.NEW, S.CONFIRMED): {OPERATER, ADMINISTRATOR},
    (S.NEW, S.CANCELLED): {KUPAC, OPERATER, ADMINISTRATOR},
    (S.PAID, S.SHIPPED): {OPERATER, ADMINISTRATOR},
    (S.PAID, S.CANCELLED): {OPERATER, ADMINISTRATOR},
    (S.CONFIRMED, S.SHIPPED): {OPERATER, ADMINISTRATOR},
    (S.CONFIRMED, S.CANCELLED): {OPERATER, ADMINISTRATOR},
    (S.SHIPPED, S.DELIVERED): {OPERATER, ADMINISTRATOR},
    (S.DELIVERED, S.CLOSED): {OPERATER, ADMINISTRATOR},
    (S.DELIVERED, S.RETURN_REQUESTED): {KUPAC},
    (S.RETURN_REQUESTED, S.RETURNED): {OPERATER, ADMINISTRATOR},
    (S.RETURN_REQUESTED, S.DELIVERED): {OPERATER, ADMINISTRATOR},  # povraćaj odbijen
    (S.RETURNED, S.CLOSED): {OPERATER, ADMINISTRATOR},
    (S.CANCELLED, S.NEW): {ADMINISTRATOR},
    (S.CANCELLED, S.CONFIRMED): {ADMINISTRATOR},
    # (NEW, PAID) radi samo uspešno plaćanje – pay_with_card()
}
RETURN_DAYS = 14  # zakonski rok za odustanak od kupovine na daljinu


class OrderProblem(Exception):
    """Porudžbina ne može da se napravi (nema robe, cena promenjena...)."""


class InvalidTransition(ValidationError):
    pass


@dataclass
class Line:
    product_id: int
    quantity: int
    expected_price: Decimal | None = None  # cena koju je kupac video (web); API je ne šalje


def place_order(order: Order, lines, user=None) -> Order:
    """
    Pravi porudžbinu u jednoj transakciji. `order` je nesačuvan Order sa podacima kupca.
    Redovi proizvoda se zaključavaju (SELECT ... FOR UPDATE) da dve porudžbine ne prodaju isti komad;
    cena se uvek uzima iz baze.
    """
    if not lines:
        raise OrderProblem("Porudžbina nema nijedan proizvod.")
    shop = SiteSettings.load()
    with transaction.atomic():
        if user is not None and user.is_authenticated:
            order.user = user
        order.status = S.NEW
        order.terms_accepted_at = order.terms_accepted_at or timezone.now()
        order.save()
        items_cost = Decimal("0")
        for line in lines:
            if line.quantity < 1:
                raise OrderProblem("Količina mora biti najmanje 1.")
            product = Product.objects.select_for_update().filter(pk=line.product_id).first()
            if product is None or not product.available:
                raise OrderProblem(f"„{product.name if product else line.product_id}” više nije u ponudi.")
            if product.stock < line.quantity:
                raise OrderProblem(f"Za „{product.name}” na stanju je ostalo {product.stock} kom.")
            if line.expected_price is not None and product.price != line.expected_price:
                raise OrderProblem(f"Cena za „{product.name}” je upravo promenjena.")
            Product.objects.filter(pk=product.pk).update(stock=F("stock") - line.quantity)
            OrderItem.objects.create(order=order, product=product, price=product.price, quantity=line.quantity)
            items_cost += product.price * line.quantity
        order.shipping_cost = shop.shipping_for(items_cost)
        order.save(update_fields=["shipping_cost"])
    return order


def can_change(user, order, new_status):
    role = role_of(user)
    if role is None:
        return False
    if role == KUPAC and order.user_id != user.id:
        return False
    allowed_roles = TRANSITION_ROLES.get((order.status, new_status), set())
    if role not in allowed_roles:
        return False
    if (order.status, new_status) == (S.DELIVERED, S.RETURN_REQUESTED):
        delivered_at = order.history.filter(new_status=S.DELIVERED).order_by("-created").first()
        if delivered_at and (timezone.now() - delivered_at.created).days > RETURN_DAYS:
            return False
    return True


def available_actions(user, order):
    return [s for s in order.allowed_next() if can_change(user, order, s)]


def change_status(order: Order, new_status: str, user, note: str = "") -> Order:
    """Menja stanje porudžbine uz proveru prelaza (model) i ovlašćenja (uloga)."""
    if new_status not in S.values:
        raise InvalidTransition({"status": f"Nepoznato stanje „{new_status}”."})
    if not Order.can_transition(order.status, new_status) or order.status == new_status:
        raise InvalidTransition({"status": f"Prelaz „{order.get_status_display()}” → "
                                           f"„{S(new_status).label}” nije dozvoljen."})
    if not can_change(user, order, new_status):
        raise PermissionDenied("Nemate ovlašćenje za ovu promenu stanja.")
    order.status = new_status
    order._changed_by = user
    order._change_note = note
    order.clean_fields(exclude=[f.name for f in Order._meta.fields if f.name != "status"])
    order.clean()  # dijagram prelaza + dovoljno robe pri vraćanju otkazane u rad
    order.save()
    return order


def pay_with_card(order: Order, user, number, exp_month, exp_year, cvv) -> Payment:
    """
    Simulirano plaćanje karticom. Uspešno → porudžbina prelazi u „plaćena”.
    Neuspešno → zapis o odbijenoj transakciji, porudžbina ostaje „kreirana” (kupac može ponovo).
    """
    if not user.is_authenticated or order.user_id != getattr(user, "id", None):
        raise PermissionDenied("Plaća samo kupac koji je napravio porudžbinu.")
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != S.NEW:
            raise InvalidTransition({"status": "Plaća se samo porudžbina u stanju „Kreirana”."})
        if order.payment_method != Order.PaymentMethod.CARD:
            raise InvalidTransition({"payment_method": "Ova porudžbina se plaća pouzećem."})
        amount = order.get_total_cost()
        result = payments.charge(number, exp_month, exp_year, cvv, amount)  # CardDataError ide pozivaocu
        payment = Payment.objects.create(
            order=order, method=Payment.Method.CARD, amount=amount, card_last4=result.last4,
            status=Payment.Result.SUCCESS if result.success else Payment.Result.FAILED,
            failure_reason=result.reason, transaction_id=result.transaction_id)
        if result.success:
            order.status = S.PAID
            order._changed_by = user
            order._change_note = f"Uplata {result.transaction_id}"
            order.save()
    return payment
