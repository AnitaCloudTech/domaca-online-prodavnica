from django.contrib import admin

from .models import Page, SiteSettings


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    fieldsets = [
        ("Podaci o prodavcu (prikazuju se na sajtu, obavezno pre prodaje)", {"fields": [
            "seller_name", "seller_address", ("seller_pib", "seller_mb", "seller_activity"),
            ("contact_email", "contact_phone"), "contact_hours"]}),
        ("Dostava", {"fields": [("shipping_price", "free_shipping_over"), "delivery_days"]}),
        ("Obaveštenja", {"fields": ["order_notification_email"]}),
    ]

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "in_footer", "order", "updated"]
    list_editable = ["in_footer", "order"]
    prepopulated_fields = {"slug": ("title",)}
