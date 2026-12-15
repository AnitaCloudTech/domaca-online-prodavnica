from django.contrib import admin
from django.utils.html import format_html

from .models import Category, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["thumb", "name", "category", "price", "stock", "available", "updated"]
    list_display_links = ["thumb", "name"]
    list_filter = ["available", "category"]
    list_editable = ["price", "stock", "available"]
    search_fields = ["name", "producer", "description"]
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ["preview"]
    fieldsets = [
        (None, {"fields": ["category", "name", "slug", "producer", "description"]}),
        ("Cena i lager", {"fields": ["price", "stock", "available"]}),
        ("Slika", {"fields": ["image", "preview", "image_credit", "image_source_url", "image_license_url"]}),
    ]

    @admin.display(description="")
    def thumb(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="width:40px;height:50px;object-fit:cover;border-radius:4px">', obj.image.url)
        return "–"

    @admin.display(description="pregled")
    def preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="max-width:240px;border-radius:8px">', obj.image.url)
        return "Nema slike"
