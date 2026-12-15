from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from cart.forms import CartAddProductForm

from .models import Category, Product

SORTS = {
    "preporuka": ("Preporučeno", ["-stock", "name"]),
    "cena": ("Cena: od najniže", ["price"]),
    "-cena": ("Cena: od najviše", ["-price"]),
    "naziv": ("Naziv: A–Š", ["name"]),
    "novo": ("Najnovije", ["-created"]),
}


def home(request):
    available = Product.objects.filter(available=True).select_related("category")
    with_photo = available.exclude(image="")
    hero = list(with_photo.filter(stock__gt=0)[:3])

    categories = []
    for c in Category.objects.annotate(n=Count("products", filter=Q(products__available=True))).filter(n__gt=0):
        cover = c.products.filter(available=True).exclude(image="").first()
        categories.append({"category": c, "count": c.n, "cover": cover})

    producers = {}
    for p in available.exclude(producer=""):
        entry = producers.setdefault(p.producer, {"name": p.producer, "products": []})
        entry["products"].append(p)

    return render(request, "shop/home.html", {
        "hero": hero,
        "categories": categories,
        "featured": available.filter(stock__gt=0).order_by("-created")[:8],
        "producers": sorted(producers.values(), key=lambda e: -len(e["products"])),
    })


def product_list(request, category_slug=None):
    category = None
    products = Product.objects.filter(available=True).select_related("category")

    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=category)

    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(producer__icontains=query))

    in_stock = request.GET.get("na_stanju") == "1"
    if in_stock:
        products = products.filter(stock__gt=0)

    sort = request.GET.get("sort", "preporuka")
    if sort not in SORTS:
        sort = "preporuka"
    products = products.order_by(*SORTS[sort][1])

    page = Paginator(products, 12).get_page(request.GET.get("strana"))
    return render(request, "shop/product_list.html", {
        "category": category, "page": page, "query": query, "sort": sort,
        "sorts": [(k, v[0]) for k, v in SORTS.items()], "in_stock": in_stock,
        "total": page.paginator.count,
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.select_related("category"), slug=slug, available=True)
    related = Product.objects.filter(category=product.category, available=True).exclude(pk=product.pk)[:4]
    same_maker = Product.objects.filter(producer=product.producer, available=True).exclude(pk=product.pk)[:4] if product.producer else []
    return render(request, "shop/product_detail.html", {
        "product": product, "form": CartAddProductForm(max_qty=product.stock),
        "related": related, "same_maker": same_maker,
    })


def credits(request):
    products = Product.objects.exclude(image="").exclude(image_credit="").order_by("name")
    return render(request, "shop/credits.html", {"products": products})
