from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from orders.models import Order
from shop.models import Category, Product


class ShopFlowTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Med", slug="med")
        self.product = Product.objects.create(category=cat, name="Bagremov med", slug="bagremov-med",
                                              price=Decimal("1200"), stock=5)

    def test_list_and_detail(self):
        self.assertContains(self.client.get(reverse("shop:product_list")), "Bagremov med")
        self.assertContains(self.client.get(self.product.get_absolute_url()), "1.200\u00a0RSD")

    def test_search(self):
        self.assertContains(self.client.get(reverse("shop:product_list"), {"q": "bagrem"}), "Bagremov med")
        self.assertNotContains(self.client.get(reverse("shop:product_list"), {"q": "ajvar"}), "Bagremov med")

    def test_cart_and_checkout_reduces_stock(self):
        self.client.post(reverse("cart:add", args=[self.product.id]), {"quantity": 2})
        resp = self.client.post(reverse("orders:create"), {
            "first_name": "Marko", "last_name": "Marković", "email": "marko@example.com",
            "phone": "0641234567", "address": "Obrenovićeva 1", "postal_code": "18000", "city": "Niš",
            "accept_terms": "on",
        }, follow=True)
        self.assertContains(resp, "je primljena")
        order = Order.objects.get()
        self.assertEqual(order.get_items_cost(), Decimal("2400"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_cannot_exceed_stock(self):
        self.client.post(reverse("cart:add", args=[self.product.id]), {"quantity": 50})
        session_cart = self.client.session["cart"]
        self.assertEqual(session_cart[str(self.product.id)]["quantity"], 5)

    def test_home_page(self):
        resp = self.client.get(reverse("shop:home"))
        self.assertContains(resp, "Bagremov med")
        self.assertContains(resp, "Kategorije")

    def test_sort_and_stock_filter(self):
        cat = self.product.category
        Product.objects.create(category=cat, name="Livadski med", slug="livadski", price=Decimal("900"), stock=0)
        resp = self.client.get(reverse("shop:product_list"), {"sort": "cena"})
        names = [p.name for p in resp.context["page"].object_list]
        self.assertEqual(names, ["Livadski med", "Bagremov med"])
        resp = self.client.get(reverse("shop:product_list"), {"na_stanju": "1"})
        self.assertEqual([p.name for p in resp.context["page"].object_list], ["Bagremov med"])
        # nepoznat sort ne obara stranicu
        self.assertEqual(self.client.get(reverse("shop:product_list"), {"sort": "x; DROP"}).status_code, 200)

    def test_quick_add_returns_to_page_but_blocks_external_redirect(self):
        url = reverse("cart:add", args=[self.product.id])
        r = self.client.post(url, {"quantity": 1, "next": "/proizvodi/?sort=cena"})
        self.assertRedirects(r, "/proizvodi/?sort=cena", fetch_redirect_response=False)
        r = self.client.post(url, {"quantity": 1, "next": "https://zli-sajt.example/"})
        self.assertRedirects(r, reverse("cart:detail"), fetch_redirect_response=False)

    def test_price_format(self):
        from shop.templatetags.shop_extras import maker, place, rsd
        self.assertEqual(rsd(Decimal("1200.00")), "1.200\u00a0RSD")
        self.assertEqual(rsd(650), "650\u00a0RSD")
        self.assertEqual(rsd(Decimal("12500")), "12.500\u00a0RSD")
        self.assertEqual(place("Pršutana Pirot"), "")
        self.assertEqual(place("Mlekara X, Stara planina"), "Stara planina")
        self.assertEqual(maker("Mlekara X, Stara planina"), "Mlekara X")

    def test_health(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})


# ------------------------------------------------------------------ preuzimanje slika
import io as _io
import shutil
import tempfile
from unittest import mock

from django.core.management import call_command
from django.test import override_settings
from PIL import Image

from shop.management.commands.fetch_images import Command as FetchCommand, candidate_from_page, crop_to_card, license_ok


def run_fetch(client, **kwargs):
    out = _io.StringIO()
    with mock.patch.object(FetchCommand, "client_factory", lambda self=None: client):
        call_command("fetch_images", stdout=out, **kwargs)
    return out.getvalue()


def _jpeg(w, h):
    buf = _io.BytesIO()
    Image.new("RGB", (w, h), (200, 40, 30)).save(buf, "JPEG")
    return buf.getvalue()


def _page(title, lic="CC BY-SA 4.0", artist='<a href="x">Mila Petrović</a>', mime="image/jpeg"):
    return {"title": f"File:{title}", "imageinfo": [{
        "mime": mime, "thumburl": f"https://upload.example/{title}", "descriptionurl": f"https://commons.example/{title}",
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": artist},
                        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}}]}


class FakeCommons:
    """Glumi Wikimedia API bez mreže."""
    def __init__(self, titles=None, searches=None):
        self.titles, self.searches, self.downloads = titles or {}, searches or {}, []

    def by_title(self, title):
        return [self.titles[title]] if title in self.titles else []

    def search(self, term, limit=6):
        return self.searches.get(term, [])

    def download(self, url):
        self.downloads.append(url)
        return _jpeg(1600, 900)


class ImageFetchTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        cat = Category.objects.create(name="Zimnica", slug="zimnica")
        self.ajvar = Product.objects.create(category=cat, name="Ajvar", slug="ajvar-pecene-paprike", price=650, stock=3)
        self.med = Product.objects.create(category=cat, name="Bagremov med", slug="bagremov-med", price=1200, stock=3)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def test_license_filter(self):
        for ok in ["CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain", "Attribution"]:
            self.assertTrue(license_ok(ok), ok)
        for bad in ["CC BY-NC 2.0", "CC BY-ND 4.0", "", "All rights reserved"]:
            self.assertFalse(license_ok(bad), bad)

    def test_crop_is_card_shape(self):
        img = Image.open(_io.BytesIO(crop_to_card(_jpeg(1600, 900))))
        self.assertEqual(img.size, (800, 1000))
        self.assertEqual(img.format, "JPEG")

    def test_candidate_strips_html_and_rejects_svg(self):
        cand = candidate_from_page(_page("Ajvar, Srbija.jpg"))
        self.assertIn("Mila Petrović / CC BY-SA 4.0", cand["credit"])
        self.assertNotIn("<a", cand["credit"])
        self.assertIsNone(candidate_from_page(_page("logo.svg", mime="image/svg+xml")))

    def test_curated_file_first_then_search_fallback(self):
        client = FakeCommons(
            titles={"Ajvar, Srbija.jpg": _page("Ajvar, Srbija.jpg")},
            searches={"acacia honey": [_page("NC med.jpg", lic="CC BY-NC 2.0"), _page("Honey.jpg", lic="CC0")]},
        )
        run_fetch(client)
        self.ajvar.refresh_from_db(); self.med.refresh_from_db()
        self.assertTrue(self.ajvar.image.name.endswith(".jpg"))
        self.assertIn("Wikimedia Commons", self.ajvar.image_credit)
        self.assertEqual(self.ajvar.image_source_url, "https://commons.example/Ajvar, Srbija.jpg")
        self.assertIn("CC0", self.med.image_credit)          # NC slika je preskočena
        with self.ajvar.image.open() as f:
            self.assertEqual(Image.open(f).size, (800, 1000))

    def test_local_seed_image_wins_and_needs_no_network(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with open(f"{folder}/bagremov-med.png", "wb") as f:
            Image.new("RGB", (900, 900), (240, 180, 20)).save(f, "PNG")
        with open(f"{folder}/bagremov-med.txt", "w", encoding="utf-8") as f:
            f.write("Ana Anić / CC0\nhttps://primer.rs/med\n")
        client = FakeCommons(searches={"acacia honey": [_page("Honey.jpg", lic="CC0")]})
        with mock.patch.object(FetchCommand, "local_dir", folder):
            run_fetch(client, only="bagremov-med")
        self.med.refresh_from_db()
        self.assertEqual(client.downloads, [])                 # Commons nije ni pitan
        self.assertEqual(self.med.image_credit, "Ana Anić / CC0")
        self.assertEqual(self.med.image_source_url, "https://primer.rs/med")
        with self.med.image.open() as f:
            self.assertEqual(Image.open(f).size, (800, 1000))

    def test_existing_image_kept_unless_force(self):
        client = FakeCommons(titles={"Ajvar, Srbija.jpg": _page("Ajvar, Srbija.jpg")})
        run_fetch(client, only="ajvar-pecene-paprike")
        run_fetch(client, only="ajvar-pecene-paprike")
        self.assertEqual(len(client.downloads), 1)
        run_fetch(client, only="ajvar-pecene-paprike", force=True)
        self.assertEqual(len(client.downloads), 2)

    def test_network_error_does_not_crash(self):
        class Broken(FakeCommons):
            def by_title(self, title):
                raise OSError("nema mreže")
        self.assertIn("Bez slike ostali", run_fetch(Broken()))

    def test_long_cyrillic_source_url_is_saved(self):
        # Ovo je pad iz prakse: ćirilični naziv fajla daje link duži od 200 znakova
        title = "Пинџур - толчени пиперки со лук, домат.jpg"
        page = _page(title)
        long_url = "https://commons.wikimedia.org/wiki/File:" + "%D0%9F%D0%B8" * 60 + ".jpg"
        page["imageinfo"][0]["descriptionurl"] = long_url
        self.assertGreater(len(long_url), 200)
        cat = self.ajvar.category
        pindjur = Product.objects.create(category=cat, name="Pinđur", slug="pindjur", price=520, stock=3)
        run_fetch(FakeCommons(titles={title: page}), only="pindjur")
        pindjur.refresh_from_db()
        self.assertEqual(pindjur.image_source_url, long_url)
        self.assertTrue(pindjur.image)

    def test_search_rejects_unrelated_titles(self):
        cat = self.ajvar.category
        prsuta = Product.objects.create(category=cat, name="Goveđa pršuta", slug="goveda-prsuta", price=3900, stock=1)
        client = FakeCommons(searches={
            "bresaola": [_page("Grocery store in Rome.jpg"), _page("Bresaola della Valtellina.jpg")],
        })
        run_fetch(client, only="goveda-prsuta")
        prsuta.refresh_from_db()
        self.assertIn("Bresaola", client.downloads[0])
        self.assertEqual(len(client.downloads), 1)

    def test_one_failing_product_does_not_stop_others(self):
        client = FakeCommons(
            titles={"Ajvar, Srbija.jpg": _page("Ajvar, Srbija.jpg")},
            searches={"acacia honey": [_page("Acacia honey.jpg", lic="CC0")]},
        )
        original_save = Product.save

        def flaky_save(obj, *a, **kw):
            if obj.slug == "ajvar-pecene-paprike" and obj.image_credit:
                raise RuntimeError("simulirana greška baze")
            return original_save(obj, *a, **kw)

        with mock.patch.object(Product, "save", flaky_save):
            out = run_fetch(client)
        self.ajvar.refresh_from_db(); self.med.refresh_from_db()
        self.assertFalse(self.ajvar.image)          # neuspeli proizvod nije delimično sačuvan
        self.assertTrue(self.med.image)             # ostali su obrađeni
        self.assertIn("nije sačuvano", out)

    def test_credit_shown_on_pages(self):
        client = FakeCommons(titles={"Ajvar, Srbija.jpg": _page("Ajvar, Srbija.jpg")})
        run_fetch(client, only="ajvar-pecene-paprike")
        self.assertContains(self.client.get(self.ajvar.get_absolute_url()), "Mila Petrović")
        self.assertContains(self.client.get(reverse("shop:credits")), "Izvorna fotografija")
