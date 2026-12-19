"""
Preuzima slike proizvoda sa Wikimedia Commons (samo slobodne licence) i zapisuje autora i licencu.

    python manage.py fetch_images            # samo proizvodi bez slike
    python manage.py fetch_images --force    # zameni i postojeće slike
    python manage.py fetch_images --only ajvar-pecene-paprike

Redosled za svaki proizvod:
  1. sopstvena slika iz shop/seed_images/<slug>.jpg (ide u Docker image, pa ostaje i posle restarta)
  2. ručno odabrani fajlovi sa Commons-a
  3. pretraga po ključnim rečima
Uz sopstvenu sliku može da stoji <slug>.txt: prvi red je autor i licenca, drugi (nije obavezan) link izvora.
Slika se seče na odnos 4:5 (oblik kartice) i čuva kao JPEG 800x1000.
"""
import io
import json
import re
import time
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageOps

from shop.models import Product

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "DomacaRadnja/1.0 (Django prodavnica; https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)"
TARGET = (800, 1000)
LOCAL_DIR = Path(__file__).resolve().parents[2] / "seed_images"
LOCAL_EXT = (".jpg", ".jpeg", ".png", ".webp")
LOCAL_CREDIT = "Fotografija: autorka projekta"

# Ručno odabrane fotografije (redom po prioritetu) + rezervni pojmovi za pretragu
SOURCES = {
    "ajvar-pecene-paprike": {
        "files": ["Ajvar, Srbija.jpg", "Homemade Ajvar.jpg", "Ajvar1.jpg"],
        "search": ["ajvar jar", "ajvar"],
        "match": ["ajvar", "ајвар"],
    },
    "pindjur": {
        "files": ["Пинџур - толчени пиперки со лук, домат.jpg", "Pindjur2.JPG", "Pindjur1.JPG"],
        "search": ["pindjur"],
        "match": ["pindjur", "pinđur", "pinxhur", "пинџур", "пинђур"],
    },
    "kisela-babura": {"files": [], "search": ["pickled peppers jar", "pickled peppers", "turšija"],
                      "match": ["pepper", "paprika", "turšija", "tursija", "pickle"]},
    "bagremov-med": {"files": [], "search": ["acacia honey", "honey jar"],
                     "match": ["honey", "miel", "acacia", "bagrem", "мед"]},
    "livadski-med": {"files": ["Small Honey Jar with Honeycomb - 51330849013.jpg", "Honey from jar.jpg"],
                     "search": ["wildflower honey jar", "honey jar", "honey"],
                     "match": ["honey", "miel", "мед"]},
    "propolis-kapi": {"files": ["Прополис.jpg", "Propolis - 2017.jpg", "Propolis taruvaik.jpg"], "search": ["propolis tincture", "propolis"], "match": ["propolis", "прополис"]},
    "sir-iz-kace": {"files": ["Bulgarischer Salzlakenkäse ist nicht immer Schafskäse.jpg", "Feta Cheese.jpg",
                              "White brine cheese 2.jpg"],
                    "search": ["Sjenica cheese", "Serbian white cheese", "white brined cheese"],
                    "match": ["cheese", "sir", "sirenje", "сир", "feta", "fromage"]},
    "kajmak": {
        "files": ["Kaymak from Montenegro 01.jpg", "Kaymak in Montenegro.jpg"],
        "search": ["kajmak", "kaymak"],
        "match": ["kajmak", "kaymak", "кајмак"],
    },
    "peglana-kobasica": {
        "files": ["Пеглана кобасица, бренд Пирота.jpg"],
        "search": ["Pirot sausage", "peglana kobasica"],
        "match": ["peglana", "пеглана", "pirot", "sausage", "kobasica"],
    },
    "goveda-prsuta": {
        "files": ["Bresaola.jpg"],
        "search": ["bresaola", "goveđa pršuta", "beef prosciutto", "cured beef"],
        "match": ["bresaola", "prosciutto", "pršut", "prsut", "пршут", "cured beef", "pastırma", "pastirma"],
    },
}

ALLOWED = ("cc0", "public domain", "cc by", "attribution", "pd-")
FORBIDDEN = re.compile(r"\b(nc|nd)\b", re.I)


def strip_html(value):
    return unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def license_ok(short_name):
    name = (short_name or "").lower()
    return bool(name) and any(a in name for a in ALLOWED) and not FORBIDDEN.search(name)


def crop_to_card(data):
    """Seče sliku po sredini na 4:5 i smanjuje na 800x1000. Vraća JPEG bajtove."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img = ImageOps.fit(img, TARGET, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True, progressive=True)
    return out.getvalue()


class CommonsClient:
    def __init__(self, delay=0.5):
        self.delay = delay

    def _get(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        time.sleep(self.delay)  # pristojno prema Wikimedia serverima
        return data

    def api(self, **params):
        params.update(format="json", formatversion="2")
        return json.loads(self._get(f"{API}?{urllib.parse.urlencode(params)}"))

    def download(self, url):
        return self._get(url)

    def _info_params(self):
        return {"prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": "1200"}

    def by_title(self, title):
        res = self.api(action="query", titles=f"File:{title}", **self._info_params())
        return [p for p in res.get("query", {}).get("pages", []) if not p.get("missing")]

    def search(self, term, limit=6):
        res = self.api(action="query", generator="search", gsrnamespace="6",
                       gsrsearch=f"{term} filetype:bitmap", gsrlimit=str(limit), **self._info_params())
        pages = res.get("query", {}).get("pages", [])
        return sorted(pages, key=lambda p: p.get("index", 0))


def title_matches(page, words):
    """Kod pretrage prihvatamo samo fajlove čiji naziv pominje proizvod."""
    if not words:
        return True
    title = page.get("title", "").lower()
    return any(w.lower() in title for w in words)


def fit(product, field, value):
    """Vrednost koja je duža od polja u bazi: tekst se skraćuje, link se izostavlja (skraćen link ne radi)."""
    limit = product._meta.get_field(field).max_length
    if value and len(value) > limit:
        return value[:limit - 1] + "…" if field == "image_credit" else ""
    return value


def candidate_from_page(page):
    """Iz odgovora API-ja vraća dict sa url-om i zaslugama, ili None ako licenca ne odgovara."""
    info = (page.get("imageinfo") or [{}])[0]
    if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
        return None
    meta = info.get("extmetadata", {})
    lic = meta.get("LicenseShortName", {}).get("value", "")
    if not license_ok(lic):
        return None
    artist = strip_html(meta.get("Artist", {}).get("value", "")) or "nepoznat autor"
    return {
        "title": page.get("title", ""),
        "url": info.get("thumburl") or info.get("url"),
        "credit": f"{artist[:150]} / {strip_html(lic)}, Wikimedia Commons (isečeno)",
        "source_url": info.get("descriptionurl", ""),
        "license_url": meta.get("LicenseUrl", {}).get("value", ""),
    }


def local_candidate(slug, folder):
    """Sopstvena slika iz repozitorijuma, ako postoji. Vraća dict sa bajtovima i zaslugama."""
    for ext in LOCAL_EXT:
        path = folder / f"{slug}{ext}"
        if path.is_file():
            credit, source = LOCAL_CREDIT, ""
            txt = folder / f"{slug}.txt"
            if txt.is_file():
                lines = [l.strip() for l in txt.read_text(encoding="utf-8").splitlines() if l.strip()]
                credit = lines[0] if lines else credit
                source = lines[1] if len(lines) > 1 and lines[1].startswith("https://") else ""
            return {"title": f"seed_images/{path.name}", "data": path.read_bytes(),
                    "credit": credit, "source_url": source, "license_url": ""}
    return None


class Command(BaseCommand):
    help = "Preuzima slobodno licencirane slike proizvoda sa Wikimedia Commons"
    client_factory = CommonsClient  # testovi ovo zamenjuju lažnim serverom
    local_dir = LOCAL_DIR

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="zameni i postojeće slike")
        parser.add_argument("--only", help="slug jednog proizvoda")

    def handle(self, *args, force=False, only=None, **options):
        client = self.client_factory()
        products = Product.objects.all()
        if only:
            products = products.filter(slug=only)

        done, skipped, failed = 0, 0, []
        for product in products:
            if product.image and not force and product.image.storage.exists(product.image.name):
                skipped += 1
                continue
            source = SOURCES.get(product.slug, {"files": [], "search": [product.name]})
            try:
                cand = local_candidate(product.slug, Path(self.local_dir))
                if cand:
                    jpeg = crop_to_card(cand["data"])
                else:
                    cand = self.find(client, source)
                    if not cand:
                        failed.append(product.name)
                        self.stdout.write(self.style.WARNING(f"  {product.name}: nije pronađena slika sa slobodnom licencom"))
                        continue
                    jpeg = crop_to_card(client.download(cand["url"]))
            except Exception as e:  # mreža, neispravna slika...
                failed.append(product.name)
                self.stdout.write(self.style.WARNING(f"  {product.name}: greška ({e})"))
                continue

            old_image = product.image.name if product.image else ""
            try:
                product.image_credit = fit(product, "image_credit", cand["credit"])
                product.image_source_url = fit(product, "image_source_url", cand["source_url"])
                product.image_license_url = fit(product, "image_license_url", cand["license_url"])
                product.image.save(f"{product.slug}.jpg", ContentFile(jpeg), save=False)
                product.save()
            except Exception as e:  # npr. greška baze: ne prekidamo ostale proizvode
                if product.image and product.image.name != old_image:
                    product.image.delete(save=False)
                failed.append(product.name)
                self.stdout.write(self.style.WARNING(f"  {product.name}: nije sačuvano ({e})"))
                continue
            if old_image and old_image != product.image.name:
                product.image.storage.delete(old_image)
            done += 1
            self.stdout.write(f"  {product.name}: {cand['title']}")

        self.stdout.write(self.style.SUCCESS(f"Gotovo. Novih slika: {done}, preskočeno (već imaju sliku): {skipped}"))
        if failed:
            self.stdout.write(self.style.WARNING("Bez slike ostali: " + ", ".join(failed) + ". Stavi sliku u shop/seed_images/<slug>.jpg."))

    def find(self, client, source):
        for title in source.get("files", []):
            for page in client.by_title(title):
                cand = candidate_from_page(page)
                if cand:
                    return cand
        for term in source.get("search", []):
            for page in client.search(term):
                if not title_matches(page, source.get("match")):
                    continue
                cand = candidate_from_page(page)
                if cand:
                    return cand
        return None
