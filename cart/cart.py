"""
Korpa se čuva u sesiji, pa radi i za neulogovane kupce.

U sesiji se pamte samo količina i cena u trenutku dodavanja. Prikaz i porudžbina uvek koriste
TRENUTNU cenu iz baze; zapamćena cena služi samo da kupcu pokažemo da se cena promenila.
"""
from decimal import Decimal

from django.conf import settings

from shop.models import Product


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.setdefault(settings.CART_SESSION_ID, {})
        self._items = None

    def add(self, product, quantity=1, override=False):
        pid = str(product.id)
        item = self.cart.setdefault(pid, {"quantity": 0, "price": str(product.price)})
        item["quantity"] = quantity if override else item["quantity"] + quantity
        item["quantity"] = max(1, min(item["quantity"], product.stock))
        self.save()

    def remove(self, product):
        self.cart.pop(str(product.id), None)
        self.save()

    def save(self):
        self._items = None
        self.session.modified = True

    def clear(self):
        self.session.pop(settings.CART_SESSION_ID, None)
        self.session.modified = True
        self.cart, self._items = {}, None

    def acknowledge_prices(self):
        """Kupac je video nove cene: pamtimo ih da poruka o promeni ne bi stalno stajala."""
        changed = False
        for item in self.items():
            stored = self.cart[str(item["product"].id)]
            if stored["price"] != str(item["product"].price):
                stored["price"] = str(item["product"].price)
                changed = True
        if changed:
            self.session.modified = True

    def items(self):
        if self._items is None:
            products = Product.objects.filter(id__in=self.cart.keys())
            by_id = {str(p.id): p for p in products}
            result = []
            for pid, stored in list(self.cart.items()):
                product = by_id.get(pid)
                if product is None:  # proizvod obrisan u međuvremenu
                    continue
                price = product.price
                old_price = Decimal(stored["price"])
                result.append({
                    "product": product,
                    "quantity": stored["quantity"],
                    "price": price,
                    "old_price": old_price if old_price != price else None,
                    "total_price": price * stored["quantity"],
                    "unavailable": not product.available or product.stock <= 0,
                    "too_many": product.available and 0 < product.stock < stored["quantity"],
                })
            self._items = result
        return self._items

    def __iter__(self):
        return iter(self.items())

    def __len__(self):
        return sum(item["quantity"] for item in self.cart.values())

    def get_total_price(self):
        return sum((i["total_price"] for i in self.items() if not i["unavailable"]), Decimal("0"))

    @property
    def has_problems(self):
        return any(i["unavailable"] or i["too_many"] for i in self.items())

    @property
    def has_price_changes(self):
        return any(i["old_price"] is not None for i in self.items())
