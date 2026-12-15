from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.models import SiteSettings
from shop.models import Product

from .cart import Cart
from .forms import CartAddProductForm


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, id=product_id, available=True)
    if not product.in_stock:
        messages.error(request, f"{product.name} trenutno nije na stanju.")
        return redirect(product.get_absolute_url())
    form = CartAddProductForm(request.POST)
    if form.is_valid():
        Cart(request).add(product, form.cleaned_data["quantity"], form.cleaned_data["override"])
        if form.cleaned_data["override"]:
            messages.success(request, "Korpa je ažurirana.")
        else:
            messages.success(request, f"{product.name} je dodat u korpu.")
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                                    require_https=request.is_secure()):
        return redirect(next_url)
    return redirect("cart:detail")


@require_POST
def cart_remove(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    Cart(request).remove(product)
    return redirect("cart:detail")


def cart_detail(request):
    cart = Cart(request)
    shop = SiteSettings.load()
    subtotal = cart.get_total_price()
    shipping = shop.shipping_for(subtotal)
    remaining = (shop.free_shipping_over - subtotal) if shop.free_shipping_over and shipping else 0
    response = render(request, "cart/detail.html", {
        "items": cart.items(), "subtotal": subtotal, "shipping": shipping, "total": subtotal + shipping,
        "free_remaining": remaining,
        "free_progress": int(min(100, subtotal / shop.free_shipping_over * 100)) if shop.free_shipping_over else 0,
    })
    cart.acknowledge_prices()  # kupac je video nove cene
    return response
