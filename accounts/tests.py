from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django_otp.plugins.otp_static.models import StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .roles import ADMINISTRATOR, OPERATER, assign_role
from .testing import current_code, totp_device

PASSWORD = "Jaka-Lozinka-2026"


class AdminTwoFactorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = assign_role(User.objects.create_user("administrator", "a@example.com", PASSWORD), ADMINISTRATOR)
        self.operater = assign_role(User.objects.create_user("operater", "o@example.com", PASSWORD), OPERATER)
        self.kupac = User.objects.create_user("kupac", "k@example.com", PASSWORD)

    def password_login(self, user):
        self.assertTrue(self.client.login(username=user.username, password=PASSWORD))

    def test_admin_without_device_is_sent_to_setup(self):
        self.password_login(self.admin)
        for url in ("/admin/", "/izvestaji/", "/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, url)
            self.assertTrue(resp["Location"].startswith(reverse("2fa_setup")), resp["Location"])

    def test_setup_flow_enables_2fa_and_shows_backup_codes(self):
        Token.objects.create(user=self.admin)  # token izdat pre 2FA mora da prestane da važi
        self.password_login(self.admin)
        self.assertEqual(self.client.get(reverse("2fa_setup")).status_code, 200)
        qr = self.client.get(reverse("2fa_qr"))
        self.assertEqual(qr["Content-Type"], "image/svg+xml")
        device = TOTPDevice.objects.get(user=self.admin, confirmed=False)

        resp = self.client.post(reverse("2fa_setup"), {"code": "000000", "next": "/admin/"})
        self.assertContains(resp, "nije ispravan")
        device.refresh_from_db()
        self.assertFalse(device.confirmed)
        device.throttle_reset()

        resp = self.client.post(reverse("2fa_setup"), {"code": current_code(device), "next": "/admin/"})
        self.assertContains(resp, "Rezervni kodovi")
        self.assertEqual(len(resp.context["codes"]), 8)
        device.refresh_from_db()
        self.assertTrue(device.confirmed)
        self.assertFalse(Token.objects.filter(user=self.admin).exists())
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get(reverse("2fa_qr")).status_code, 404)  # ključ se više ne prikazuje

    def test_admin_with_device_must_enter_code(self):
        device = totp_device(self.admin)
        self.password_login(self.admin)
        resp = self.client.get("/admin/")
        self.assertTrue(resp["Location"].startswith(reverse("2fa_verify")))

        resp = self.client.post(reverse("2fa_verify"), {"code": "123456", "next": "/admin/"})
        self.assertContains(resp, "nije ispravan")
        self.assertEqual(self.client.get("/admin/").status_code, 302)

        device.throttle_reset()
        resp = self.client.post(reverse("2fa_verify"), {"code": current_code(device), "next": "/admin/"})
        self.assertRedirects(resp, "/admin/")
        self.assertEqual(self.client.get("/izvestaji/").status_code, 200)

    def test_wrong_codes_are_throttled(self):
        device = totp_device(self.admin)
        self.password_login(self.admin)
        self.client.post(reverse("2fa_verify"), {"code": "111111"})
        # odmah posle greške ni ispravan kod ne prolazi (uređaj traži pauzu)
        resp = self.client.post(reverse("2fa_verify"), {"code": current_code(device)})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_backup_code_works_only_once(self):
        totp_device(self.admin)
        self.password_login(self.admin)
        self.client.get(reverse("2fa_verify"))
        from .twofactor import _new_backup_codes
        code = _new_backup_codes(self.admin)[0]
        resp = self.client.post(reverse("2fa_verify"), {"code": code, "next": "/admin/"})
        self.assertRedirects(resp, "/admin/")
        self.assertFalse(StaticToken.objects.filter(token=code).exists())

    def test_next_cannot_redirect_to_other_site(self):
        device = totp_device(self.admin)
        self.password_login(self.admin)
        resp = self.client.post(reverse("2fa_verify"), {"code": current_code(device), "next": "https://zli-sajt.com/"})
        self.assertRedirects(resp, "/admin/", fetch_redirect_response=False)

    def test_unverified_admin_session_blocked_on_api(self):
        self.password_login(self.admin)
        self.assertEqual(self.client.get("/api/porudzbine/").status_code, 403)

    def test_operater_and_kupac_are_not_affected(self):
        self.password_login(self.operater)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.client.logout()
        self.password_login(self.kupac)
        self.assertEqual(self.client.get("/porudzbine/moje/").status_code, 200)
        self.assertEqual(self.client.get(reverse("2fa_setup")).status_code, 302)


class AdminTwoFactorApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.admin = assign_role(User.objects.create_user("administrator", "a@example.com", PASSWORD), ADMINISTRATOR)

    def token(self, **extra):
        return self.api.post("/api/auth/token/", {"username": "administrator", "password": PASSWORD, **extra},
                             format="json")

    def test_admin_without_2fa_gets_no_token(self):
        self.assertEqual(self.token().status_code, 403)

    def test_admin_token_requires_valid_code(self):
        device = totp_device(self.admin)
        self.assertEqual(self.token().status_code, 400)
        device.throttle_reset()
        self.assertEqual(self.token(otp="000000").status_code, 400)
        device.throttle_reset()
        resp = self.token(otp=current_code(device))
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["role"], "administrator")

    def test_old_admin_token_rejected_until_2fa_enabled(self):
        token = Token.objects.create(user=self.admin)
        self.api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(self.api.get("/api/porudzbine/").status_code, 401)
