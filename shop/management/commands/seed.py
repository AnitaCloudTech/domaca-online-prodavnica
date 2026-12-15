"""Puni bazu probnim podacima: python manage.py seed"""
from decimal import Decimal

from django.core.management.base import BaseCommand

from shop.models import Category, Product

DATA = {
    ("Zimnica", "zimnica"): [
        ("Ajvar od pečenih paprika", "ajvar-pecene-paprike", "Domaćinstvo Jovanović, Leskovac", "650", 40,
         "Ljuti ajvar od pečene leskovačke paprike, kuvan na otvorenoj vatri. Tegla 720 g."),
        ("Pinđur", "pindjur", "Domaćinstvo Jovanović, Leskovac", "520", 25,
         "Paprika, paradajz i patlidžan, blago ljut. Tegla 680 g."),
        ("Kisela paprika babura", "kisela-babura", "Gazdinstvo Petrović, Aleksinac", "420", 18,
         "Cele babure u blagom rasolu. Tegla 1 l."),
    ],
    ("Med i pčelinji proizvodi", "med"): [
        ("Bagremov med", "bagremov-med", "Pčelarstvo Stojanović, Suva planina", "1200", 30,
         "Svetao, blag med koji dugo ne kristališe. 900 g."),
        ("Livadski med", "livadski-med", "Pčelarstvo Stojanović, Suva planina", "1050", 22,
         "Med sa planinskih livada, izraženog ukusa. 900 g."),
        ("Propolis kapi", "propolis-kapi", "Pčelarstvo Stojanović, Suva planina", "480", 50,
         "Alkoholni rastvor propolisa, 20 ml."),
    ],
    ("Mlečni proizvodi", "mlecni"): [
        ("Sir iz kace", "sir-iz-kace", "Mlekara Stara planina", "1400", 12,
         "Punomasni kravlji sir, zreo 60 dana. Cena za 1 kg."),
        ("Kajmak", "kajmak", "Mlekara Stara planina", "1800", 8,
         "Mladi kajmak, skidan ručno. Cena za 1 kg."),
    ],
    ("Suvo meso", "suvo-meso"): [
        ("Pirotska peglana kobasica", "peglana-kobasica", "Pršutana Pirot", "2600", 15,
         "Sušena kobasica od junećeg, ovčijeg i kozjeg mesa. Cena za 1 kg."),
        ("Goveđa pršuta", "goveda-prsuta", "Pršutana Pirot", "3900", 0,
         "Sušena na vetru, rezana na tanko. Cena za 1 kg."),
    ],
}


class Command(BaseCommand):
    help = "Ubacuje probne kategorije i proizvode (bezbedno pokretati više puta)"

    def handle(self, *args, **options):
        created = 0
        for (cat_name, cat_slug), products in DATA.items():
            category, _ = Category.objects.get_or_create(slug=cat_slug, defaults={"name": cat_name})
            for name, slug, producer, price, stock, desc in products:
                _, was_created = Product.objects.get_or_create(slug=slug, defaults={
                    "category": category, "name": name, "producer": producer,
                    "price": Decimal(price), "stock": stock, "description": desc,
                })
                created += was_created
        self.stdout.write(self.style.SUCCESS(f"Gotovo. Novih proizvoda: {created}"))
