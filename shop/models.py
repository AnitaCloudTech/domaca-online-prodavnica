from django.db import models
from django.urls import reverse


class Category(models.Model):
    name = models.CharField("naziv", max_length=100)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "kategorija"
        verbose_name_plural = "kategorije"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shop:product_list_by_category", args=[self.slug])


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.PROTECT, verbose_name="kategorija")
    name = models.CharField("naziv", max_length=200)
    slug = models.SlugField(unique=True)
    producer = models.CharField("proizvođač", max_length=150, blank=True)
    image = models.ImageField("slika", upload_to="products/%Y/%m/", blank=True)
    image_credit = models.CharField("autor i licenca slike", max_length=300, blank=True,
                                    help_text="Obavezno za slike pod Creative Commons licencom.")
    image_source_url = models.URLField("izvor slike", max_length=1000, blank=True)
    image_license_url = models.URLField("link licence", max_length=1000, blank=True)
    description = models.TextField("opis", blank=True)
    price = models.DecimalField("cena (RSD)", max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField("na stanju", default=0)
    available = models.BooleanField("dostupno", default=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["slug"]), models.Index(fields=["-created"])]
        verbose_name = "proizvod"
        verbose_name_plural = "proizvodi"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shop:product_detail", args=[self.slug])

    @property
    def in_stock(self):
        return self.available and self.stock > 0
