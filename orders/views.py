from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from cart.cart import Cart
from core.models import SiteSettings

from . import services
from .emails import send_order_emails
from .forms import CardPaymentForm, OrderCreateForm
from .models import Order
from .payments import CardDataError
from .services import Line, OrderProblem


def order_create(request):
    cart = Cart(request)
    items = cart.items()
    if not items:
        return redirect("cart:detail")
    if cart.has_problems:
        messages.error(request, "Neki proizvodi u korpi više nisu dostupni u toj količini. Proverite korpu.")
        return redirect("cart:detail")

    shop = SiteSettings.load()
    subtotal = cart.get_total_price()

    if request.method == "POST" and cart.has_price_changes:
        messages.error(request, "Cena nekog proizvoda se promenila dok ste poručivali. Pogledajte nove cene u korpi.")
        return redirect("cart:detail")

    if request.method == "POST":
        form = OrderCreateForm(request.POST)
        if form.is_valid():
            order = form.save(commit=False)
            if order.payment_method == Order.PaymentMethod.CARD and not request.user.is_authenticated:
                form.add_error("payment_method", "Za plaćanje karticom potrebno je da se prijavite.")
            else:
                order.terms_accepted_at = timezone.now()
                lines = [Line(i["product"].pk, i["quantity"], expected_price=i["price"]) for i in items]
                try:
                    services.place_order(order, lines, request.user)
                except OrderProblem as e:
                    messages.error(request, f"{e} Proverite korpu i pokušajte ponovo.")
                    return redirect("cart:detail")
                transaction.on_commit(lambda: send_order_emails(order, request))
                cart.clear()
                request.session["last_order_id"] = order.id
                if order.payment_method == Order.PaymentMethod.CARD:
                    return redirect("orders:pay", order_id=order.id)
                return redirect("orders:thanks", order_id=order.id)
    else:
        initial = {}
        if request.user.is_authenticated:
            u = request.user
            initial = {"first_name": u.first_name, "last_name": u.last_name, "email": u.email}
            last = u.orders.first()
            if last:
                initial.update(phone=last.phone, address=last.address, postal_code=last.postal_code, city=last.city)
        form = OrderCreateForm(initial=initial)

    response = render(request, "orders/create.html", {
        "form": form, "items": items, "subtotal": subtotal, "shipping": shop.shipping_for(subtotal),
        "total": subtotal + shop.shipping_for(subtotal),
    })
    cart.acknowledge_prices()  # kupac je video ove cene
    return response


def order_thanks(request, order_id):
    # Stranicu zahvalnosti vidi samo ko je upravo poručio (ista sesija) ili vlasnik naloga
    allowed = Q(pk=request.session.get("last_order_id") or 0)
    if request.user.is_authenticated:
        allowed |= Q(user=request.user)
    order = get_object_or_404(Order.objects.filter(allowed), id=order_id)
    return render(request, "orders/created.html", {"order": order})


@login_required
def order_pay(request, order_id):
    """Korak plaćanja karticom (simulacija). Neuspešna transakcija ostavlja porudžbinu „Kreirana”."""
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.status != Order.Status.NEW or order.payment_method != Order.PaymentMethod.CARD:
        return redirect(order.get_absolute_url())
    form = CardPaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            payment = services.pay_with_card(order, request.user, d["number"], d["exp_month"], d["exp_year"], d["cvv"])
        except CardDataError as e:
            form.add_error(None, str(e))
        else:
            if payment.status == payment.Result.SUCCESS:
                messages.success(request, f"Uplata je uspela (transakcija {payment.transaction_id}).")
                return redirect("orders:thanks", order_id=order.id)
            messages.error(request, f"Plaćanje nije uspelo: {payment.failure_reason} Pokušajte ponovo.")
            return redirect("orders:pay", order_id=order.id)
    return render(request, "orders/pay.html", {"order": order, "form": form,
                                                "failed": order.payments.filter(status="failed")})


@login_required
def my_orders(request):
    orders = request.user.orders.prefetch_related("items__product")
    return render(request, "orders/my_orders.html", {"orders": orders})


@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    actions = [(s, Order.Status(s).label) for s in services.available_actions(request.user, order)]
    return render(request, "orders/detail.html", {
        "order": order, "actions": actions,
        "can_pay": order.status == Order.Status.NEW and order.payment_method == Order.PaymentMethod.CARD,
        "history": order.history.all(), "payments": order.payments.all(),
    })


@login_required
@require_POST
def order_change_status(request, order_id):
    """Kupac: otkazivanje nove porudžbine i zahtev za povraćaj (ostalo radi operater)."""
    order = get_object_or_404(Order, id=order_id, user=request.user)
    try:
        services.change_status(order, request.POST.get("status", ""), request.user,
                               note=request.POST.get("note", "")[:250])
    except PermissionDenied as e:
        messages.error(request, str(e))
    except ValidationError as e:
        messages.error(request, "; ".join(e.messages))
    else:
        messages.success(request, f"Porudžbina #{order.id}: {order.get_status_display()}.")
    return redirect(order.get_absolute_url())
