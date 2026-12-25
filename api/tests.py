"""Integracioni testovi REST API-ja: pravi HTTP zahtevi kroz ceo sloj (URL → autentifikacija → uloga → baza)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.roles import ADMINISTRATOR, OPERATER, assign_role
from accounts.testing import current_code, totp_device
from accounts.twofactor import requires_2fa
from core.models import SiteSettings
from orders.models import Order
from shop.models import Category, Product

PASSWORD = "Test-lozinka-2026"
NEXT_YEAR = timezone.localdate().year + 1
SHIPPING = {"first_name": "Jelena", "last_name": "Ilić", "email": "jelena@example.com", "phone": "064 123 4567",
            "address": "Nemanjina 5", "postal_code": "11000", "city": "Beograd", "accept_terms": True}


class ApiBase(APITestCase):
    def setUp(self):
        cache.clear()
        cat = Category.objects.create(name="Med", slug="med")
        self.honey = Product.objects.create(category=cat, name="Bagremov med", slug="bagremov", price=Decimal("1200"), stock=10)
        self.hidden = Product.objects.create(category=cat, name="Skriven", slug="skriven", price=Decimal("1"), stock=1, available=False)
        shop = SiteSettings.load()
        shop.shipping_price, shop.free_shipping_over = Decimal("450"), Decimal("5000")
        shop.save()
        self.kupac = User.objects.create_user("kupac", "kupac@example.com", PASSWORD)
        self.drugi = User.objects.create_user("drugi", "drugi@example.com", PASSWORD)
        self.operater = assign_role(User.objects.create_user("operater", "op@example.com", PASSWORD), OPERATER)
        self.admin = assign_role(User.objects.create_user("administrator", "adm@example.com", PASSWORD), ADMINISTRATOR)

    def login(self, user):
        data = {"username": user.username, "password": PASSWORD}
        if requires_2fa(user):  # administrator šalje i 2FA kod (nov uređaj, jer se isti kod ne prima dvaput)
            data["otp"] = current_code(totp_device(user))
        resp = self.client.post("/api/auth/token/", data, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {resp.json()['token']}")
        return resp.json()

    def create_order(self, qty=2, method="cod"):
        resp = self.client.post("/api/porudzbine/", {**SHIPPING, "payment_method": method,
                                                     "items": [{"product": self.honey.id, "quantity": qty}]},
                                format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def set_status(self, order_id, status):
        return self.client.post(f"/api/porudzbine/{order_id}/status/", {"status": status}, format="json")


class AuthApiTests(ApiBase):
    def test_token_login_returns_role(self):
        self.assertEqual(self.login(self.kupac)["role"], "kupac")
        self.assertEqual(self.login(self.operater)["role"], "operater")
        self.assertEqual(self.login(self.admin)["role"], "administrator")

    def test_wrong_password_and_lockout_after_5_attempts(self):
        for _ in range(5):
            r = self.client.post("/api/auth/token/", {"username": "kupac", "password": "pogresna"}, format="json")
            self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/auth/token/", {"username": "kupac", "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("blokirana", r.json()["detail"])

    def test_register_hashes_password(self):
        r = self.client.post("/api/auth/registracija/", {"username": "nova", "first_name": "Nova", "last_name": "Kupac",
                                                         "email": "nova@example.com", "password": "Jaka-Lozinka-77"},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["user"]["role"], "kupac")
        user = User.objects.get(username="nova")
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertNotIn("Jaka-Lozinka-77", user.password)

    def test_weak_password_rejected(self):
        r = self.client.post("/api/auth/registracija/", {"username": "slab", "first_name": "A", "last_name": "B",
                                                         "email": "s@example.com", "password": "123"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_unauthenticated_requests_rejected(self):
        self.assertEqual(self.client.get("/api/porudzbine/").status_code, 401)
        self.assertEqual(self.client.get("/api/izvestaji/promet/").status_code, 401)


class CatalogApiTests(ApiBase):
    def test_public_list_hides_unavailable(self):
        r = self.client.get("/api/proizvodi/")
        self.assertEqual(r.status_code, 200)
        names = [p["name"] for p in r.json()["results"]]
        self.assertEqual(names, ["Bagremov med"])

    def test_search_is_safe_from_sql_injection(self):
        r = self.client.get("/api/proizvodi/", {"q": "' OR 1=1 --"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 0)

    def test_customer_cannot_change_catalog_operater_changes_only_stock(self):
        self.login(self.kupac)
        self.assertEqual(self.client.patch(f"/api/proizvodi/{self.honey.id}/", {"stock": 99}, format="json").status_code, 403)
        self.login(self.operater)
        r = self.client.patch(f"/api/proizvodi/{self.honey.id}/", {"stock": 50, "price": "1"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.honey.refresh_from_db()
        self.assertEqual((self.honey.stock, self.honey.price), (50, Decimal("1200")))   # cenu ne može
        self.assertEqual(self.client.delete(f"/api/proizvodi/{self.honey.id}/").status_code, 403)


class OrderApiTests(ApiBase):
    def test_create_order_uses_db_price_and_reduces_stock(self):
        self.login(self.kupac)
        data = self.create_order(2)
        self.assertEqual(data["status"], "new")
        self.assertEqual(Decimal(data["total"]), Decimal("2850"))          # 2 × 1.200 + 450
        self.assertIn("cancelled", data["allowed_next"])
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 8)

    def test_order_validation(self):
        self.login(self.kupac)
        r = self.client.post("/api/porudzbine/", {**SHIPPING, "accept_terms": False, "phone": "x",
                                                  "items": []}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.json()), {"accept_terms", "phone", "items"})
        r = self.client.post("/api/porudzbine/", {**SHIPPING, "items": [{"product": self.honey.id, "quantity": 11}]},
                             format="json")
        self.assertEqual(r.status_code, 409)

    def test_customer_sees_only_own_orders(self):
        self.login(self.kupac)
        order = self.create_order()
        self.login(self.drugi)
        self.assertEqual(self.client.get("/api/porudzbine/").json()["count"], 0)
        self.assertEqual(self.client.get(f"/api/porudzbine/{order['id']}/").status_code, 404)
        self.login(self.operater)
        self.assertEqual(self.client.get("/api/porudzbine/").json()["count"], 1)

    def test_full_process_cod_over_api(self):
        self.login(self.kupac)
        oid = self.create_order()["id"]
        self.assertEqual(self.set_status(oid, "confirmed").status_code, 403)  # dozvoljen prelaz, ali ne za kupca
        self.login(self.operater)
        self.assertEqual(self.set_status(oid, "delivered").status_code, 409)  # nedozvoljen prelaz
        for st in ("confirmed", "shipped", "delivered"):
            r = self.set_status(oid, st)
            self.assertEqual(r.status_code, 200, r.content)
        self.login(self.kupac)
        self.assertEqual(self.set_status(oid, "return_requested").status_code, 200)
        self.login(self.operater)
        r = self.set_status(oid, "returned")
        self.assertEqual(r.json()["status"], "returned")
        self.assertEqual([h["new_status"] for h in r.json()["history"]],
                         ["confirmed", "shipped", "delivered", "return_requested", "returned"])
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 10)
        kinds = [(p["kind"], p["amount"]) for p in r.json()["payments"]]
        self.assertIn(("refund", "2850.00"), kinds)                       # pouzeće naplaćeno, pa vraćeno

    def test_card_payment_failed_then_success(self):
        self.login(self.kupac)
        oid = self.create_order(method="card")["id"]
        card = {"exp_month": 12, "exp_year": NEXT_YEAR, "cvv": "123"}
        r = self.client.post(f"/api/porudzbine/{oid}/placanje/", {**card, "card_number": "4000 0000 0000 0002"}, format="json")
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.json()["status"], "failed")
        self.assertEqual(Order.objects.get(pk=oid).status, "new")
        r = self.client.post(f"/api/porudzbine/{oid}/placanje/", {**card, "card_number": "1234"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/porudzbine/{oid}/placanje/", {**card, "card_number": "4242424242424242"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["card_last4"], "4242")
        self.assertNotIn("cvv", r.json())
        self.assertEqual(Order.objects.get(pk=oid).status, "paid")
        r = self.client.post(f"/api/porudzbine/{oid}/placanje/", {**card, "card_number": "4242424242424242"}, format="json")
        self.assertEqual(r.status_code, 409)                                  # ne plaća se dvaput

    def test_staff_cannot_place_orders(self):
        self.login(self.operater)
        r = self.client.post("/api/porudzbine/", {**SHIPPING, "items": [{"product": self.honey.id, "quantity": 1}]},
                             format="json")
        self.assertEqual(r.status_code, 403)

    def test_xss_in_note_is_stored_as_text(self):
        self.login(self.kupac)
        r = self.client.post("/api/porudzbine/", {**SHIPPING, "note": "<script>alert(1)</script>",
                                                  "items": [{"product": self.honey.id, "quantity": 1}]}, format="json")
        self.assertEqual(r["Content-Type"], "application/json")
        self.client.credentials()
        self.client.force_login(self.kupac)
        page = self.client.get(f"/porudzbine/{r.json()['id']}/")
        self.assertNotContains(page, "<script>alert(1)</script>")
        self.assertContains(page, "&lt;script&gt;")


class ReportApiTests(ApiBase):
    def test_reports_only_for_administrator(self):
        for user, code in ((self.kupac, 403), (self.operater, 403), (self.admin, 200)):
            self.login(user)
            for name in ("promet", "kupci", "proizvodi", "placanja"):
                self.assertEqual(self.client.get(f"/api/izvestaji/{name}/").status_code, code, (user, name))

    def test_revenue_report_with_date_filter(self):
        self.login(self.kupac)
        oid = self.create_order(2)["id"]
        self.login(self.operater)
        self.set_status(oid, "confirmed")
        self.login(self.admin)
        today = timezone.localdate().isoformat()
        r = self.client.get("/api/izvestaji/promet/", {"od": today, "do": today}).json()
        self.assertEqual(r["totals"]["orders"], 1)
        self.assertEqual(Decimal(str(r["totals"]["total"])), Decimal("2850"))
        r = self.client.get("/api/izvestaji/promet/", {"od": "2020-01-01", "do": "2020-01-31"}).json()
        self.assertEqual(r["totals"]["orders"], 0)


class AccountApiTests(ApiBase):
    def test_export_and_delete_account(self):
        self.login(self.kupac)
        data = self.client.get("/api/auth/ja/podaci/").json()
        self.assertEqual(data["nalog"]["email"], "kupac@example.com")
        self.assertEqual(self.client.delete("/api/auth/ja/", {"password": "pogresna"}, format="json").status_code, 400)
        self.assertEqual(self.client.delete("/api/auth/ja/", {"password": PASSWORD}, format="json").status_code, 204)
        self.assertFalse(User.objects.filter(username="kupac").exists())

    def test_delete_blocked_with_active_order(self):
        self.login(self.kupac)
        self.create_order()
        self.assertEqual(self.client.delete("/api/auth/ja/", {"password": PASSWORD}, format="json").status_code, 409)


class DocsTests(ApiBase):
    def test_openapi_schema_and_swagger_ui(self):
        r = self.client.get("/api/schema/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"/api/porudzbine/{id}/placanje/", r.content)
        self.assertIn(b"tokenAuth", r.content)
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)
