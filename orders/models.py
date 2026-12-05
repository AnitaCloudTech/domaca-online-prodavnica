import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F
from django.urls import reverse

from shop.models import Product


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Kreirana"
        PAID = "paid", "Plaćena"
        CONFIRMED = "confirmed", "Potvrđena (pouzeće)"
        SHIPPED = "shipped", "Poslata"
        DELIVERED = "delivered", "Isporučena"
        RETURN_REQUESTED = "return_requested", "Zatražen povraćaj"
        RETURNED = "returned", "Vraćena"
        CLOSED = "closed", "Zatvorena"
        CANCELLED = "cancelled", "Otkazana"

    class PaymentMethod(models.TextChoices):
        COD = "cod", "Pouzećem"
        CARD = "card", "Platnom karticom (simulacija)"

    # Dozvoljeni prelazi između stanja. Sve ostalo se odbija (ValidationError).
    TRANSITIONS = {
        Status.NEW: {Status.PAID, Status.CONFIRMED, Status.CANCELLED},
        Status.PAID: {Status.SHIPPED, Status.CANCELLED},
        Status.CONFIRMED: {Status.SHIPPED, Status.CANCELLED},
        Status.SHIPPED: {Status.DELIVERED},
        Status.DELIVERED: {Status.CLOSED, Status.RETURN_REQUESTED},
        Status.RETURN_REQUESTED: {Status.RETURNED, Status.DELIVERED},
        Status.RETURNED: {Status.CLOSED},
        Status.CLOSED: set(),
        Status.CANCELLED: {Status.NEW, Status.CONFIRMED},  # admin vraća otkazanu u rad
    }
    # Stanja u kojima roba nije kod kupca nego na lageru
    STOCK_RELEASED = {Status.CANCELLED, Status.RETURNED}
    # Stanja koja ulaze u promet (izveštaji)
    REVENUE_STATUSES = {Status.PAID, Status.CONFIRMED, Status.SHIPPED, Status.DELIVERED,
                        Status.RETURN_REQUESTED, Status.CLOSED}

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="orders", verbose_name="korisnik")
    first_name = models.CharField("ime", max_length=60)
    last_name = models.CharField("prezime", max_length=60)
    email = models.EmailField("e-pošta")
    phone = models.CharField("telefon", max_length=30)
    address = models.CharField("adresa", max_length=250)
    postal_code = models.CharField("poštanski broj", max_length=10)
    city = models.CharField("mesto", max_length=100)
    note = models.TextField("napomena", blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    payment_method = models.CharField("način plaćanja", max_length=10, choices=PaymentMethod.choices,
                                      default=PaymentMethod.COD)
    shipping_cost = models.DecimalField("dostava (RSD)", max_digits=8, decimal_places=2, default=Decimal("0"))
    terms_accepted_at = models.DateTimeField("prihvaćeni uslovi", null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["-created"])]
        verbose_name = "porudžbina"
        verbose_name_plural = "porudžbine"

    def __str__(self):
        return f"Porudžbina #{self.id}"

    def get_absolute_url(self):
        return reverse("orders:detail", args=[self.id])

    def get_items_cost(self):
        return sum((item.get_cost() for item in self.items.all()), Decimal("0"))

    def get_total_cost(self):
        return self.get_items_cost() + self.shipping_cost

    def paid_amount(self):
        """Neto plaćeno: uspešne uplate minus izvršeni povraćaji."""
        ok = self.payments.filter(status=Payment.Result.SUCCESS)
        charged = sum((p.amount for p in ok if p.kind == Payment.Kind.CHARGE), Decimal("0"))
        refunded = sum((p.amount for p in ok if p.kind == Payment.Kind.REFUND), Decimal("0"))
        return charged - refunded

    @property
    def is_paid(self):
        return self.paid_amount() > 0

    @property
    def is_refunded(self):
        return self.payments.filter(kind=Payment.Kind.REFUND, status=Payment.Result.SUCCESS).exists()

    def _refund(self):
        """Povraćaj novca pri otkazivanju plaćene ili pri vraćanju isporučene porudžbine (simulacija)."""
        amount = self.paid_amount()
        if amount <= 0:
            return None
        last = self.payments.filter(status=Payment.Result.SUCCESS, kind=Payment.Kind.CHARGE).first()
        return Payment.objects.create(
            order=self, kind=Payment.Kind.REFUND, method=last.method if last else Payment.Method.COD,
            amount=amount, status=Payment.Result.SUCCESS, card_last4=last.card_last4 if last else "",
            transaction_id="SIM-R-" + uuid.uuid4().hex[:14].upper())

    # ---------- lager prati status porudžbine ----------
    def _previous_status(self):
        if not self.pk:
            return None
        return Order.objects.filter(pk=self.pk).values_list("status", flat=True).first()

    @classmethod
    def can_transition(cls, old, new):
        return old == new or new in cls.TRANSITIONS.get(old, set())

    def allowed_next(self):
        return sorted(self.TRANSITIONS.get(self.status, set()))

    def _check_transition(self, old):
        if old and not self.can_transition(old, self.status):
            raise ValidationError({"status": f"Prelaz „{self.Status(old).label}” → „{self.Status(self.status).label}” "
                                             f"nije dozvoljen."}, code="invalid_transition")

    def clean(self):
        old = self._previous_status()
        self._check_transition(old)
        # Vraćanje otkazane/vraćene porudžbine u rad je moguće samo ako ima dovoljno robe
        if old in self.STOCK_RELEASED and self.status not in self.STOCK_RELEASED:
            missing = [i.product.name for i in self.items.select_related("product") if i.product.stock < i.quantity]
            if missing:
                raise ValidationError({"status": "Nema dovoljno na stanju za: " + ", ".join(missing)})

    def save(self, *args, **kwargs):
        with transaction.atomic():
            old = None
            if self.pk:
                old = Order.objects.select_for_update().filter(pk=self.pk).values_list("status", flat=True).first()
            if old and old != self.status:
                self._check_transition(old)
                released_before, released_now = old in self.STOCK_RELEASED, self.status in self.STOCK_RELEASED
                if released_now and not released_before:
                    self._return_stock()
                elif released_before and not released_now:
                    self._take_stock()
            super().save(*args, **kwargs)
            if old and old != self.status:
                OrderStatusChange.objects.create(order=self, old_status=old, new_status=self.status,
                                                 changed_by=getattr(self, "_changed_by", None),
                                                 note=getattr(self, "_change_note", ""))
                if self.status in self.STOCK_RELEASED:
                    self._refund()  # novac se vraća kupcu (ako je bilo uplate)
                if self.status == self.Status.DELIVERED and self.payment_method == self.PaymentMethod.COD \
                        and not self.is_paid:
                    # Pouzeće: kurir naplaćuje pri isporuci, pa tada beležimo uspešnu uplatu
                    Payment.objects.create(order=self, method=Payment.Method.COD, amount=self.get_total_cost(),
                                           status=Payment.Result.SUCCESS)
        if old and old != self.status:
            from .emails import notify_status_change  # izbegava kružni import
            transaction.on_commit(lambda: notify_status_change(self))

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            if self.status not in self.STOCK_RELEASED:
                self._return_stock()
            return super().delete(*args, **kwargs)

    def _return_stock(self):
        for item in self.items.all():
            Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)

    def _take_stock(self):
        with transaction.atomic():
            for item in self.items.all():
                product = Product.objects.select_for_update().get(pk=item.product_id)
                if product.stock < item.quantity:
                    raise ValidationError(f"Nema dovoljno „{product.name}” na stanju ({product.stock} kom.).")
                Product.objects.filter(pk=product.pk).update(stock=F("stock") - item.quantity)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, related_name="order_items", on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return str(self.id)

    def get_cost(self):
        return self.price * self.quantity


class OrderStatusChange(models.Model):
    """Istorija prelaza stanja: ko je, kada i iz kog u koje stanje promenio porudžbinu."""
    order = models.ForeignKey(Order, related_name="history", on_delete=models.CASCADE)
    old_status = models.CharField(max_length=20, choices=Order.Status.choices)
    new_status = models.CharField(max_length=20, choices=Order.Status.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    note = models.CharField(max_length=250, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "id"]
        verbose_name = "promena stanja"
        verbose_name_plural = "istorija stanja"

    def __str__(self):
        return f"#{self.order_id}: {self.old_status} → {self.new_status}"


class Payment(models.Model):
    """
    Simulirana uplata. Pravi platni sistem se ne koristi: broj kartice se nikad ne čuva,
    pamte se samo poslednje 4 cifre i rezultat (uspešna ili odbijena transakcija).
    """
    class Method(models.TextChoices):
        CARD = "card", "Kartica (simulacija)"
        COD = "cod", "Pouzeće"

    class Result(models.TextChoices):
        SUCCESS = "success", "Uspešna"
        FAILED = "failed", "Odbijena"

    class Kind(models.TextChoices):
        CHARGE = "charge", "Uplata"
        REFUND = "refund", "Povraćaj novca"

    order = models.ForeignKey(Order, related_name="payments", on_delete=models.CASCADE)
    kind = models.CharField("vrsta", max_length=10, choices=Kind.choices, default=Kind.CHARGE)
    method = models.CharField(max_length=10, choices=Method.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=Result.choices)
    card_last4 = models.CharField(max_length=4, blank=True)
    failure_reason = models.CharField(max_length=200, blank=True)
    transaction_id = models.CharField(max_length=40, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-id"]
        verbose_name = "uplata"
        verbose_name_plural = "uplate"

    def __str__(self):
        return f"{self.get_kind_display()} #{self.id} ({self.get_status_display()})"
