from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from shop.models import Category, Product

from .models import Page


class StaticSitemap(Sitemap):
    priority = 1.0

    def items(self):
        return ["shop:home", "shop:product_list"]

    def location(self, item):
        return reverse(item)


class ProductSitemap(Sitemap):
    priority = 0.8

    def items(self):
        return Product.objects.filter(available=True)

    def lastmod(self, obj):
        return obj.updated


class CategorySitemap(Sitemap):
    priority = 0.6

    def items(self):
        return Category.objects.all()


class PageSitemap(Sitemap):
    priority = 0.3

    def items(self):
        return Page.objects.all()

    def lastmod(self, obj):
        return obj.updated


sitemaps = {"static": StaticSitemap, "products": ProductSitemap, "categories": CategorySitemap, "pages": PageSitemap}
