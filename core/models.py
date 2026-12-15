from decimal import Decimal

from django.core.cache import cache
from django.db import models
from django.urls import reverse


class SiteSettings(models.Model):
    """Jedan red sa podešavanjima prodavnice, menja se u adminu."""

    # Podaci o prodavcu (zakon traži da budu vidljivi na sajtu)
    seller_name = models.CharField("naziv prodavca", max_length=200, blank=True,
                                   help_text="Npr. „Preduzetnik Anita Petrović PR, Domaća radnja”. Obavezno pre prodaje.")
    seller_address = models.CharField("adresa sedišta", max_length=250, blank=True)
    seller_pib = models.CharField("PIB", max_length=20, blank=True)
    seller_mb = models.CharField("matični broj", max_length=20, blank=True)
    seller_activity = models.CharField("šifra delatnosti", max_length=20, blank=True)
    contact_email = models.EmailField("kontakt e-pošta", blank=True)
    contact_phone = models.CharField("kontakt telefon", max_length=40, blank=True)
    contact_hours = models.CharField("radno vreme za pozive", max_length=120, blank=True, default="Radnim danima od 9 do 17 h")

    # Dostava
    shipping_price = models.DecimalField("cena dostave (RSD)", max_digits=8, decimal_places=2, default=Decimal("450"))
    free_shipping_over = models.DecimalField(
        "besplatna dostava od (RSD)", max_digits=10, decimal_places=2, default=Decimal("5000"),
        help_text="Iznos porudžbine od kog je dostava besplatna. 0 = nikad besplatna.")
    delivery_days = models.CharField("rok isporuke", max_length=60, default="2–4 radna dana")

    # Obaveštenja
    order_notification_email = models.EmailField(
        "e-pošta za nove porudžbine", blank=True,
        help_text="Ovde stiže obaveštenje za svaku novu porudžbinu.")

    class Meta:
        verbose_name = "podešavanja prodavnice"
        verbose_name_plural = "podešavanja prodavnice"

    def __str__(self):
        return "Podešavanja prodavnice"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete("site_settings")

    def delete(self, *args, **kwargs):
        pass  # podešavanja se ne brišu

    @classmethod
    def load(cls):
        obj = cache.get("site_settings")
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set("site_settings", obj, 300)
        return obj

    def shipping_for(self, subtotal):
        if subtotal <= 0:
            return Decimal("0")
        if self.free_shipping_over and subtotal >= self.free_shipping_over:
            return Decimal("0")
        return self.shipping_price

    @property
    def seller_complete(self):
        return all([self.seller_name, self.seller_address, self.seller_pib, self.seller_mb, self.contact_email])


class Page(models.Model):
    """Stranice kao Uslovi kupovine ili Privatnost. Tekst se piše u adminu."""

    title = models.CharField("naslov", max_length=150)
    slug = models.SlugField("adresa", unique=True)
    body = models.TextField(
        "tekst", blank=True,
        help_text="Prazan red odvaja pasuse. Red koji počinje sa „## ” je podnaslov, a red sa „- ” je stavka liste.")
    show_seller_info = models.BooleanField("prikaži podatke o prodavcu", default=False)
    show_shipping_info = models.BooleanField("prikaži cene dostave", default=False,
                                             help_text="Ubacuje trenutnu cenu dostave i prag za besplatnu dostavu.")
    in_footer = models.BooleanField("link u futeru", default=True)
    order = models.PositiveSmallIntegerField("redosled", default=0)
    updated = models.DateTimeField("izmenjeno", auto_now=True)

    class Meta:
        ordering = ["order", "title"]
        verbose_name = "stranica"
        verbose_name_plural = "stranice"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("core:page", args=[self.slug])
