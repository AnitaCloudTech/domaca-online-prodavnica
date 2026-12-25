"""Web stranice novih koraka: plaćanje karticom, akcije kupca, izveštaji, nalog."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.roles import ADMINISTRATOR, OPERATER, assign_role
from accounts.testing import login_verified
from core.models import SiteSettings
from shop.models import Category, Product

from .models import Order

CUSTOMER = {"first_name": "Jelena", "last_name": "Ilić", "email": "j@example.com", "phone": "064 123 4567",
            "address": "Nemanjina 5", "postal_code": "11000", "city": "Beograd", "accept_terms": "on"}


class WebFlowTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Med", slug="med")
        self.honey = Product.objects.create(category=cat, name="Med", slug="med", price=Decimal("1000"), stock=10)
        SiteSettings.load()
        self.user = User.objects.create_user("kupac", "k@example.com", "x-lozinka-123")

    def checkout(self, method):
        self.client.post(reverse("cart:add", args=[self.honey.id]), {"quantity": 1})
        self.client.get(reverse("orders:create"))
        return self.client.post(reverse("orders:create"), {**CUSTOMER, "payment_method": method})

    def test_card_checkout_requires_login(self):
        resp = self.checkout("card")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "potrebno je da se prijavite")
        self.assertFalse(Order.objects.exists())

    def test_card_checkout_goes_to_payment_step(self):
        self.client.force_login(self.user)
        resp = self.checkout("card")
        order = Order.objects.get(user=self.user)
        self.assertRedirects(resp, reverse("orders:pay", args=[order.id]))
        year = timezone.localdate().year + 1
        bad = self.client.post(reverse("orders:pay", args=[order.id]),
                               {"number": "4000000000000002", "exp_month": 12, "exp_year": year, "cvv": "123"}, follow=True)
        self.assertContains(bad, "Plaćanje nije uspelo")
        good = self.client.post(reverse("orders:pay", args=[order.id]),
                                {"number": "4242424242424242", "exp_month": 12, "exp_year": year, "cvv": "123"})
        self.assertRedirects(good, reverse("orders:thanks", args=[order.id]))
        order.refresh_from_db()
        self.assertEqual(order.status, "paid")

    def test_customer_cancels_from_detail_page(self):
        self.client.force_login(self.user)
        self.checkout("cod")
        order = Order.objects.get(user=self.user)
        page = self.client.get(order.get_absolute_url())
        self.assertContains(page, "Otkaži porudžbinu")
        self.client.post(reverse("orders:change_status", args=[order.id]), {"status": "shipped"})
        order.refresh_from_db()
        self.assertEqual(order.status, "new")
        self.client.post(reverse("orders:change_status", args=[order.id]), {"status": "cancelled"})
        order.refresh_from_db()
        self.assertEqual(order.status, "cancelled")

    def test_reports_page_only_for_admin(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("reports")).status_code, 403)
        op = assign_role(User.objects.create_user("op", password="x-lozinka-123"), OPERATER)
        self.client.force_login(op)
        self.assertEqual(self.client.get(reverse("reports")).status_code, 403)
        adm = assign_role(User.objects.create_user("adm", password="x-lozinka-123"), ADMINISTRATOR)
        self.client.force_login(adm)
        self.assertEqual(self.client.get(reverse("reports")).status_code, 302)  # bez 2FA koda nema izveštaja
        login_verified(self.client, adm)
        resp = self.client.get(reverse("reports"), {"od": "2026-01-01", "do": "nije-datum"})
        self.assertContains(resp, "Promet po periodu")

    def test_account_page_export_and_delete(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("account")), "Koje lične podatke")
        export = self.client.get(reverse("export_data"))
        self.assertEqual(export.json()["nalog"]["korisnicko_ime"], "kupac")
        self.client.post(reverse("account"), {"password": "pogresna"})
        self.assertTrue(User.objects.filter(username="kupac").exists())
        self.client.post(reverse("account"), {"password": "x-lozinka-123"})
        self.assertFalse(User.objects.filter(username="kupac").exists())
