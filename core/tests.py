from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import Page, SiteSettings
from .templatetags.pages import page_format


class PagesTests(TestCase):
    def test_default_pages_exist_and_render(self):
        for slug in ["uslovi-kupovine", "privatnost", "dostava-i-placanje", "kontakt"]:
            self.assertEqual(self.client.get(reverse("core:page", args=[slug])).status_code, 200, slug)
        self.assertContains(self.client.get("/"), "Uslovi kupovine")   # link u futeru

    def test_page_format_is_safe_and_structured(self):
        text = "## Naslov\nPrvi red\ndrugi red\n\n- stavka <b>1</b>\n- stavka 2\n\n<script>x</script>"
        html = page_format(text)
        self.assertIn("<h2>Naslov</h2>", html)
        self.assertIn("<p>Prvi red drugi red</p>", html)
        self.assertIn("<li>stavka &lt;b&gt;1&lt;/b&gt;</li>", html)
        self.assertNotIn("<script>", html)

    def test_seller_info_shown_and_missing_warning_only_for_staff(self):
        url = reverse("core:page", args=["kontakt"])
        self.assertNotContains(self.client.get(url), "nisu uneti")
        User.objects.create_superuser("admin", "a@example.com", "admin-lozinka-123")
        self.client.login(username="admin", password="admin-lozinka-123")
        self.assertContains(self.client.get(url), "nisu uneti")
        shop = SiteSettings.load()
        shop.seller_name, shop.seller_pib, shop.contact_phone = "Anita Petrović PR", "123456789", "064 000 0000"
        shop.save()
        resp = self.client.get(url)
        self.assertContains(resp, "Anita Petrović PR")
        self.assertContains(resp, "123456789")

    def test_shipping_page_uses_settings(self):
        shop = SiteSettings.load()
        shop.shipping_price = Decimal("390"); shop.save()
        self.assertContains(self.client.get(reverse("core:page", args=["dostava-i-placanje"])), "390")


class SettingsTests(TestCase):
    def test_singleton(self):
        a = SiteSettings.load()
        SiteSettings(seller_name="X").save()
        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertEqual(SiteSettings.load().seller_name, "X")
        a.delete()
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_shipping_rules(self):
        s = SiteSettings(shipping_price=Decimal("450"), free_shipping_over=Decimal("5000"))
        self.assertEqual(s.shipping_for(Decimal("4999")), Decimal("450"))
        self.assertEqual(s.shipping_for(Decimal("5000")), Decimal("0"))
        self.assertEqual(s.shipping_for(Decimal("0")), Decimal("0"))
        s.free_shipping_over = Decimal("0")
        self.assertEqual(s.shipping_for(Decimal("99999")), Decimal("450"))


class SeoTests(TestCase):
    def test_robots_and_sitemap(self):
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /admin/", robots)
        self.assertIn("sitemap.xml", robots)
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 200)


class LoginRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("ana", password="tacna-lozinka-123")
        User.objects.create_superuser("admin", "a@example.com", "admin-lozinka-123")

    def test_lockout_after_five_failures_even_with_correct_password(self):
        url = reverse("login")
        for _ in range(5):
            self.client.post(url, {"username": "ana", "password": "pogresna"})
        resp = self.client.post(url, {"username": "ana", "password": "tacna-lozinka-123"})
        self.assertContains(resp, "privremeno blokirana")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_success_resets_counter(self):
        url = reverse("login")
        for _ in range(4):
            self.client.post(url, {"username": "ana", "password": "pogresna"})
        self.client.post(url, {"username": "ana", "password": "tacna-lozinka-123"})
        self.assertIn("_auth_user_id", self.client.session)
        self.client.logout()
        for _ in range(4):
            self.client.post(url, {"username": "ana", "password": "pogresna"})
        self.client.post(url, {"username": "ana", "password": "tacna-lozinka-123"})
        self.assertIn("_auth_user_id", self.client.session)

    def test_admin_login_is_protected_too(self):
        url = reverse("admin:login")
        for _ in range(5):
            self.client.post(url, {"username": "admin", "password": "pogresna"})
        resp = self.client.post(url, {"username": "admin", "password": "admin-lozinka-123"})
        self.assertContains(resp, "privremeno blokirana")

    def test_admin_pages_render_with_theme(self):
        self.client.login(username="admin", password="admin-lozinka-123")
        resp = self.client.get(reverse("admin:index"))
        self.assertContains(resp, "admin-sub")
        self.assertEqual(self.client.get(reverse("admin:core_sitesettings_change", args=[1])).status_code, 200)


class HealthTests(TestCase):
    def test_health_works_with_any_host(self):
        # Docker proverava preko localhost-a, koji u produkciji nije u ALLOWED_HOSTS
        with self.settings(ALLOWED_HOSTS=["primer.rs"]):
            resp = self.client.get("/health/", HTTP_HOST="localhost:8000")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json(), {"status": "ok"})
            # ostale stranice i dalje odbijaju nepoznat host
            self.assertEqual(self.client.get("/", HTTP_HOST="zli-sajt.example").status_code, 400)


class SecurityHeaderTests(TestCase):
    def test_security_headers_on_every_response(self):
        resp = self.client.get("/")
        self.assertIn("frame-ancestors 'none'", resp["Content-Security-Policy"])
        self.assertIn("object-src 'none'", resp["Content-Security-Policy"])
        self.assertEqual(resp["X-Frame-Options"], "DENY")
        self.assertEqual(resp["X-Content-Type-Options"], "nosniff")
        self.assertEqual(resp["Referrer-Policy"], "same-origin")
        self.assertIn("camera=()", resp["Permissions-Policy"])
        self.assertEqual(resp["Cross-Origin-Embedder-Policy"], "require-corp")

    def test_csp_blocks_inline_scripts(self):
        csp = self.client.get("/")["Content-Security-Policy"]
        script_src = next(p for p in csp.split("; ") if p.startswith("script-src"))
        self.assertEqual(script_src, "script-src 'self'")
        self.assertNotIn("data:", script_src)

    def test_pages_have_no_inline_script(self):
        import re
        for url in ["/", "/api/docs/"]:
            html = self.client.get(url).content.decode()
            inline = [s for s in re.findall(r"<script([^>]*)>", html) if "src=" not in s and "application/json" not in s]
            self.assertEqual(inline, [], url)

    def test_swagger_script_is_served_separately(self):
        resp = self.client.get("/api/docs/?script=")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("javascript", resp["Content-Type"])

    def test_session_cookie_is_httponly(self):
        from django.conf import settings
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")


class ClientIpTests(TestCase):
    """Iza Render-a (Cloudflare) prava IP adresa kupca dolazi u zaglavlju True-Client-IP."""

    def _req(self, **meta):
        from django.test import RequestFactory
        return RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", **meta)

    def test_default_uses_remote_addr_and_ignores_forwarded_for(self):
        from core.security import client_ip
        self.assertEqual(client_ip(self._req(HTTP_X_FORWARDED_FOR="1.2.3.4")), "10.0.0.5")

    def test_configured_header_is_used(self):
        from django.test import override_settings
        from core.security import client_ip
        with override_settings(CLIENT_IP_HEADER="True-Client-IP"):
            self.assertEqual(client_ip(self._req(HTTP_TRUE_CLIENT_IP="203.0.113.7")), "203.0.113.7")
            self.assertEqual(client_ip(self._req()), "10.0.0.5")          # zaglavlja nema → REMOTE_ADDR
