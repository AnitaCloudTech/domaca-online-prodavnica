from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.testing import login_verified
from core.models import SiteSettings
from shop.models import Category, Product

from .models import Order

CUSTOMER = {
    "first_name": "Jelena", "last_name": "Ilić", "email": "jelena@example.com", "phone": "064 123 4567",
    "address": "Nemanjina 5", "postal_code": "11000", "city": "Beograd", "accept_terms": "on",
}


class OrderTestBase(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Med", slug="med")
        self.honey = Product.objects.create(category=cat, name="Bagremov med", slug="bagremov", price=Decimal("1200"), stock=10)
        self.cheese = Product.objects.create(category=cat, name="Sir", slug="sir", price=Decimal("1400"), stock=5)
        shop = SiteSettings.load()
        shop.shipping_price, shop.free_shipping_over = Decimal("450"), Decimal("5000")
        shop.order_notification_email = "vlasnica@example.com"
        shop.save()

    def add(self, product, qty=1):
        self.client.post(reverse("cart:add", args=[product.id]), {"quantity": qty})

    def checkout(self, **extra):
        self.client.get(reverse("orders:create"))  # kupac vidi stranicu za poručivanje
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("orders:create"), {**CUSTOMER, **extra})


class PriceTests(OrderTestBase):
    def test_order_uses_current_db_price_not_price_from_when_added(self):
        self.add(self.honey, 2)
        Product.objects.filter(pk=self.honey.pk).update(price=Decimal("1500"))
        # Kupac otvara korpu, vidi novu cenu i obaveštenje o promeni
        resp = self.client.get(reverse("cart:detail"))
        self.assertContains(resp, "Cena je promenjena")
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.items.get().price, Decimal("1500"))

    def test_price_change_during_checkout_sends_customer_back_to_cart(self):
        self.add(self.honey, 1)
        self.client.get(reverse("orders:create"))           # vidi 1.200
        Product.objects.filter(pk=self.honey.pk).update(price=Decimal("1300"))
        resp = self.client.post(reverse("orders:create"), CUSTOMER)
        self.assertRedirects(resp, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())

    def test_unavailable_product_blocks_checkout(self):
        self.add(self.honey, 1)
        Product.objects.filter(pk=self.honey.pk).update(available=False)
        self.assertRedirects(self.client.get(reverse("orders:create")), reverse("cart:detail"))
        self.assertContains(self.client.get(reverse("cart:detail")), "trenutno nije dostupan")


class ShippingTests(OrderTestBase):
    def test_shipping_added_below_threshold(self):
        self.add(self.honey, 1)
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.shipping_cost, Decimal("450"))
        self.assertEqual(order.get_total_cost(), Decimal("1650"))

    def test_free_shipping_from_threshold(self):
        self.add(self.honey, 5)  # 6.000 RSD
        self.checkout()
        self.assertEqual(Order.objects.get().shipping_cost, Decimal("0"))

    def test_cart_shows_remaining_to_free_shipping(self):
        self.add(self.honey, 1)
        self.assertContains(self.client.get(reverse("cart:detail")), "do besplatne dostave")


class CheckoutTests(OrderTestBase):
    def test_terms_must_be_accepted(self):
        self.add(self.honey)
        self.client.get(reverse("orders:create"))
        data = {k: v for k, v in CUSTOMER.items() if k != "accept_terms"}
        resp = self.client.post(reverse("orders:create"), data)
        self.assertContains(resp, "prihvatite uslove kupovine")
        self.assertFalse(Order.objects.exists())

    def test_terms_time_recorded_and_thanks_page_protected(self):
        self.add(self.honey)
        resp = self.checkout()
        order = Order.objects.get()
        self.assertIsNotNone(order.terms_accepted_at)
        self.assertRedirects(resp, reverse("orders:thanks", args=[order.id]))
        # neko drugi (druga sesija) ne vidi tuđu stranicu zahvalnosti
        self.client.logout()
        self.client.session.flush()
        other = self.client_class()
        self.assertEqual(other.get(reverse("orders:thanks", args=[order.id])).status_code, 404)

    def test_order_detail_only_for_owner(self):
        ana = User.objects.create_user("ana", password="lozinka-123-ana")
        User.objects.create_user("mika", password="lozinka-123-mika")
        self.client.login(username="ana", password="lozinka-123-ana")
        self.add(self.honey)
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.user, ana)
        self.assertEqual(self.client.get(order.get_absolute_url()).status_code, 200)
        self.client.login(username="mika", password="lozinka-123-mika")
        self.assertEqual(self.client.get(order.get_absolute_url()).status_code, 404)

    def test_phone_validation(self):
        self.add(self.honey)
        self.client.get(reverse("orders:create"))
        resp = self.client.post(reverse("orders:create"), {**CUSTOMER, "phone": "abc"})
        self.assertContains(resp, "ispravan broj telefona")


class EmailTests(OrderTestBase):
    def test_customer_and_owner_get_email(self):
        self.add(self.honey, 2)
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(len(mail.outbox), 2)
        to_customer, to_owner = mail.outbox
        self.assertEqual(to_customer.to, ["jelena@example.com"])
        self.assertIn(f"#{order.id}", to_customer.subject)
        self.assertIn("2.850", to_customer.body)       # 2.400 + 450 dostava
        self.assertEqual(to_owner.to, ["vlasnica@example.com"])
        self.assertIn("064 123 4567", to_owner.body)
        self.assertEqual(to_owner.reply_to, ["jelena@example.com"])

    def test_html_email_escapes_customer_input(self):
        self.add(self.honey)
        self.checkout(note="<script>alert(1)</script>")
        html = mail.outbox[0].alternatives[0][0]
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_mail_failure_does_not_break_order(self):
        self.add(self.honey)
        with self.settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                           EMAIL_HOST="127.0.0.1", EMAIL_PORT=1, EMAIL_TIMEOUT=1):
            resp = self.checkout()
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Order.objects.count(), 1)

    def test_status_change_emails_customer(self):
        self.add(self.honey)
        self.checkout()
        mail.outbox.clear()
        order = Order.objects.get()
        with self.captureOnCommitCallbacks(execute=True):
            order.status = Order.Status.CONFIRMED
            order.save()
            order.status = Order.Status.SHIPPED
            order.save()
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("poslata", mail.outbox[1].subject)


class StockTests(OrderTestBase):
    def make_order(self, qty=3):
        self.add(self.honey, qty)
        self.checkout()
        return Order.objects.get()

    def test_cancel_returns_stock_and_uncancel_takes_it_again(self):
        order = self.make_order(3)
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 7)
        order.status = Order.Status.CANCELLED; order.save()
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 10)
        order.status = Order.Status.CANCELLED; order.save()   # ponovo isto: bez duplog vraćanja
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 10)
        order.status = Order.Status.CONFIRMED; order.full_clean(); order.save()
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 7)

    def test_uncancel_blocked_when_not_enough_stock(self):
        order = self.make_order(3)
        order.status = Order.Status.CANCELLED; order.save()
        Product.objects.filter(pk=self.honey.pk).update(stock=1)
        order.status = Order.Status.CONFIRMED
        with self.assertRaises(ValidationError):
            order.full_clean()

    def test_delete_returns_stock(self):
        order = self.make_order(4)
        order.delete()
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 10)

    def test_admin_bulk_action_and_bulk_delete(self):
        admin = User.objects.create_superuser("admin", "a@example.com", "admin-lozinka-123")
        order = self.make_order(2)
        login_verified(self.client, admin)
        url = reverse("admin:orders_order_changelist")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {"action": "mark_cancelled", "_selected_action": [order.id]})
        order.refresh_from_db(); self.honey.refresh_from_db()
        self.assertEqual(order.status, "cancelled")
        self.assertEqual(self.honey.stock, 10)
        # brisanje vise porudzbina odjednom vraca robu za one koje nisu otkazane
        order.status = Order.Status.CONFIRMED; order.save()
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 8)
        self.client.post(url, {"action": "delete_selected", "_selected_action": [order.id], "post": "yes"})
        self.assertFalse(Order.objects.exists())
        self.honey.refresh_from_db(); self.assertEqual(self.honey.stock, 10)

    def test_admin_order_pages_render(self):
        admin = User.objects.create_superuser("admin", "a@example.com", "admin-lozinka-123")
        order = self.make_order(1)
        login_verified(self.client, admin)
        self.assertEqual(self.client.get(reverse("admin:orders_order_changelist")).status_code, 200)
        self.assertContains(self.client.get(reverse("admin:orders_order_change", args=[order.id])), "Ukupno")
