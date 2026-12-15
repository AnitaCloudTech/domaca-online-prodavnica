"""
Demo podaci za odbranu: testni korisnici svih uloga i istorija porudžbina za izveštaje.

    python manage.py seed_demo            # korisnici + porudžbine (bezbedno pokretati više puta)
    python manage.py seed_demo --no-orders

SAMO ZA LOKALNI RAZVOJ I DEMONSTRACIJU – lozinke su javne (README). U produkciji SEED_DEMO=0.
"""
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.roles import ADMINISTRATOR, KUPAC, OPERATER, assign_role
from orders import services
from orders.models import Order, OrderStatusChange, Payment
from shop.models import Product

DEMO_USERS = [
    # korisničko ime, lozinka, uloga, ime, prezime
    ("kupac", "Kupac2026!", KUPAC, "Jelena", "Ilić"),
    ("kupac2", "Kupac2026!", KUPAC, "Marko", "Pavlović"),
    ("operater", "Operater2026!", OPERATER, "Nikola", "Stanković"),
    ("administrator", "Admin2026!", ADMINISTRATOR, "Anita", "Mijatović"),
]
CITIES = [("Beograd", "11000"), ("Niš", "18000"), ("Novi Sad", "21000"), ("Leskovac", "16000"), ("Pirot", "18300")]
S = Order.Status


class Command(BaseCommand):
    help = "Pravi testne korisnike (kupac, operater, administrator) i demo porudžbine"

    def add_arguments(self, parser):
        parser.add_argument("--no-orders", action="store_true")

    def handle(self, *args, **opts):
        settings.EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"  # demo ne šalje mejlove
        users = {}
        for username, password, role, first, last in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username, defaults={"first_name": first, "last_name": last,
                                             "email": f"{username}@example.com"})
            if created:
                user.set_password(password)
                user.save()
            assign_role(user, role)
            users[username] = user
        self.stdout.write(self.style.SUCCESS("Testni korisnici: kupac, kupac2, operater, administrator"))

        if opts["no_orders"] or Order.objects.filter(email__endswith="@example.com").exists():
            return
        self._orders(users)

    @transaction.atomic
    def _orders(self, users):
        rnd = random.Random(355)
        products = list(Product.objects.filter(available=True, stock__gt=5))
        if not products:
            self.stdout.write("Nema proizvoda na stanju – prvo pokreni: python manage.py seed")
            return
        op = users["operater"]
        buyers = [users["kupac"], users["kupac2"]]
        extra = [("Ana", "Đorđević"), ("Ivan", "Kostić"), ("Milica", "Ristić"), ("Stefan", "Lazić")]
        now = timezone.now()
        made = 0
        for n in range(24):
            buyer = buyers[n % 2] if n % 3 else None
            first, last = (buyer.first_name, buyer.last_name) if buyer else extra[n % len(extra)]
            city, zip_code = CITIES[n % len(CITIES)]
            method = Order.PaymentMethod.CARD if buyer and n % 2 == 0 else Order.PaymentMethod.COD
            order = Order(first_name=first, last_name=last,
                          email=buyer.email if buyer else f"gost{n % len(extra) + 1}@example.com",
                          phone="064 555 01" + f"{n:02d}", address=f"Glavna {n + 1}", postal_code=zip_code,
                          city=city, payment_method=method)
            lines = [services.Line(p.pk, rnd.randint(1, 2)) for p in rnd.sample(products, rnd.randint(1, 3))]
            try:
                services.place_order(order, lines, buyer)
            except services.OrderProblem:
                continue
            # Kartica: svaka četvrta prvo bude odbijena, pa uspešna
            if method == Order.PaymentMethod.CARD:
                if n % 4 == 0:
                    services.pay_with_card(order, buyer, "4000000000000002", 12, now.year + 2, "123")
                services.pay_with_card(order, buyer, "4242424242424242", 12, now.year + 2, "123")
                order.refresh_from_db()
            path = self._path(n, method)
            for status in path:
                actor = buyer if status == S.RETURN_REQUESTED else op
                if status == S.RETURN_REQUESTED and not buyer:
                    break
                services.change_status(order, status, actor)
            # razvuci porudžbine kroz poslednjih 45 dana
            when = now - timedelta(days=45 - n * 1.8, hours=rnd.randint(0, 8))
            Order.objects.filter(pk=order.pk).update(created=when)
            OrderStatusChange.objects.filter(order=order).update(created=when + timedelta(hours=6))
            Payment.objects.filter(order=order).update(created=when + timedelta(minutes=5))
            made += 1
        self.stdout.write(self.style.SUCCESS(f"Demo porudžbina: {made}"))

    @staticmethod
    def _path(n, method):
        """Do kog stanja demo porudžbina stiže (kartica je već „plaćena”, pouzeće se prvo potvrđuje)."""
        start = [] if method == Order.PaymentMethod.CARD else [S.CONFIRMED]
        if n >= 21:
            return []                                    # nove, čekaju operatera
        if n % 7 == 3:
            return [S.CANCELLED]
        if n % 9 == 5:
            return start + [S.SHIPPED, S.DELIVERED, S.RETURN_REQUESTED, S.RETURNED]
        if n >= 18:
            return start + [S.SHIPPED]
        return start + [S.SHIPPED, S.DELIVERED, S.CLOSED]
