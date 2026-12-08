from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils.html import format_html

from . import services
from .models import Order, OrderItem, OrderStatusChange, Payment


class OrderStatusChangeInline(admin.TabularInline):
    model = OrderStatusChange
    extra = 0
    can_delete = False
    readonly_fields = ["created", "old_status", "new_status", "changed_by", "note"]

    def has_add_permission(self, request, obj=None):
        return False


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    can_delete = False
    readonly_fields = ["created", "kind", "method", "amount", "status", "card_last4", "failure_reason", "transaction_id"]

    def has_add_permission(self, request, obj=None):
        return False


class OrderAdminForm(forms.ModelForm):
    """Promena stanja kroz admin poštuje isti dijagram prelaza i ovlašćenja uloga kao API."""

    class Meta:
        model = Order
        fields = "__all__"

    def clean_status(self):
        new = self.cleaned_data["status"]
        if self.instance.pk and new != self.instance.status:
            if not Order.can_transition(self.instance.status, new):
                raise ValidationError(f"Prelaz „{self.instance.get_status_display()}” → „{Order.Status(new).label}” "
                                      f"nije dozvoljen.")
            if not services.can_change(self.request_user, self.instance, new):
                raise ValidationError("Vaša uloga nema ovlašćenje za ovu promenu stanja.")
        return new


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ["product"]
    extra = 0
    readonly_fields = ["cost"]

    @admin.display(description="ukupno")
    def cost(self, obj):
        return f"{obj.get_cost():.0f} RSD" if obj.pk else "–"


def _set_status(status, label):
    @admin.action(description=f"Označi kao: {label}")
    def action(modeladmin, request, queryset):
        done = 0
        for order in queryset:  # pojedinačno, da bi se lager, istorija i mejlovi obradili ispravno
            if order.status == status:
                continue
            try:
                services.change_status(order, status, request.user)
                done += 1
            except ValidationError as e:
                modeladmin.message_user(request, f"#{order.id}: {'; '.join(e.messages)}", messages.ERROR)
            except PermissionDenied as e:
                modeladmin.message_user(request, f"#{order.id}: {e}", messages.ERROR)
        if done:
            modeladmin.message_user(request, f"Izmenjeno porudžbina: {done}. Kupci su obavešteni mejlom.")
    action.__name__ = f"mark_{status}"
    return action


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = OrderAdminForm
    list_display = ["id", "customer", "city", "phone", "status", "payment_method", "created", "total"]
    list_filter = ["status", "payment_method", "created"]
    search_fields = ["id", "first_name", "last_name", "email", "phone", "city"]
    readonly_fields = ["created", "updated", "terms_accepted_at", "user", "totals"]
    inlines = [OrderItemInline, PaymentInline, OrderStatusChangeInline]
    date_hierarchy = "created"
    actions = [_set_status(s, l) for s, l in Order.Status.choices if s != Order.Status.NEW]
    fieldsets = [
        ("Status", {"fields": ["status", "payment_method", "totals", "shipping_cost"]}),
        ("Kupac", {"fields": [("first_name", "last_name"), ("email", "phone"), "user"]}),
        ("Isporuka", {"fields": ["address", ("postal_code", "city"), "note"]}),
        ("Evidencija", {"fields": ["created", "updated", "terms_accepted_at"], "classes": ["collapse"]}),
    ]

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form.request_user = request.user
        return form

    def save_model(self, request, obj, form, change):
        obj._changed_by = request.user
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        for order in queryset:  # pojedinačno, da se roba vrati na lager
            order.delete()

    @admin.display(description="kupac", ordering="last_name")
    def customer(self, obj):
        return f"{obj.first_name} {obj.last_name}"

    @admin.display(description="ukupno (RSD)")
    def total(self, obj):
        return f"{obj.get_total_cost():.0f}"

    @admin.display(description="obračun")
    def totals(self, obj):
        if not obj.pk:
            return "–"
        return format_html("Proizvodi: {} RSD · Dostava: {} RSD · <strong>Ukupno: {} RSD</strong>",
                           f"{obj.get_items_cost():.0f}", f"{obj.shipping_cost:.0f}", f"{obj.get_total_cost():.0f}")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["id", "order", "kind", "method", "amount", "status", "card_last4", "failure_reason", "created"]
    list_filter = ["kind", "method", "status", "created"]
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
