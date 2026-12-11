"""
Izveštaji za menadžment. Svi primaju period [date_from, date_to] (datumi, uključivo).

1. revenue_by_period   – promet po danu/nedelji/mesecu (proizvodi + dostava, broj porudžbina)
2. top_customers       – najaktivniji kupci (broj porudžbina i potrošen iznos)
3. top_products        – najprodavaniji proizvodi (količina i prihod)
4. payments_summary    – uplate (uspešne i odbijene) i povraćaji novca po načinu plaćanja
5. orders_by_status    – broj porudžbina po stanju (operativni pregled)
"""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from .models import Order, OrderItem, Payment

TRUNC = {"dan": TruncDay, "nedelja": TruncWeek, "mesec": TruncMonth}


def line_total():
    """Nov izraz pri svakom upitu (deljenje jedne instance izraza između upita nije bezbedno)."""
    return ExpressionWrapper(F("price") * F("quantity"), output_field=DecimalField(max_digits=14, decimal_places=2))


def default_period():
    today = timezone.localdate()
    return today - timedelta(days=29), today


def _bounds(date_from, date_to):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(date_from, time.min), tz)
    end = timezone.make_aware(datetime.combine(date_to + timedelta(days=1), time.min), tz)
    return start, end


def _orders(date_from, date_to, revenue_only=True):
    start, end = _bounds(date_from, date_to)
    qs = Order.objects.filter(created__gte=start, created__lt=end)
    if revenue_only:
        qs = qs.filter(status__in=Order.REVENUE_STATUSES)
    return qs


def revenue_by_period(date_from, date_to, group="dan"):
    trunc = TRUNC.get(group, TruncDay)
    orders = _orders(date_from, date_to)
    items = (OrderItem.objects.filter(order__in=orders)
             .annotate(p=trunc("order__created")).values("p")
             .annotate(items=Sum(line_total())).order_by("p"))
    ships = (orders.annotate(p=trunc("created")).values("p")
             .annotate(shipping=Sum("shipping_cost"), n=Count("id")).order_by("p"))
    rows = {}
    for r in ships:
        rows[r["p"]] = {"period": r["p"].date().isoformat() if hasattr(r["p"], "date") else str(r["p"]),
                        "orders": r["n"], "items": Decimal("0"), "shipping": r["shipping"] or Decimal("0")}
    for r in items:
        rows.setdefault(r["p"], {"period": r["p"].date().isoformat(), "orders": 0,
                                 "items": Decimal("0"), "shipping": Decimal("0")})["items"] = r["items"] or Decimal("0")
    result = [dict(v, total=v["items"] + v["shipping"]) for _, v in sorted(rows.items())]
    totals = {
        "orders": sum(r["orders"] for r in result),
        "items": sum((r["items"] for r in result), Decimal("0")),
        "shipping": sum((r["shipping"] for r in result), Decimal("0")),
    }
    totals["total"] = totals["items"] + totals["shipping"]
    totals["average_order"] = (totals["total"] / totals["orders"]).quantize(Decimal("0.01")) if totals["orders"] else Decimal("0")
    return {"rows": result, "totals": totals}


def top_customers(date_from, date_to, limit=10):
    orders = _orders(date_from, date_to)
    items = (OrderItem.objects.filter(order__in=orders).values("order__email")
             .annotate(spent=Sum(line_total())))
    spent = {r["order__email"].lower(): r["spent"] for r in items}
    rows = (orders.values("email").annotate(orders=Count("id"), shipping=Sum("shipping_cost"),
                                             first_name=F("first_name"), last_name=F("last_name")))
    merged = {}
    for r in rows:
        key = r["email"].lower()
        m = merged.setdefault(key, {"email": key, "name": f"{r['first_name']} {r['last_name']}",
                                    "orders": 0, "spent": Decimal("0")})
        m["orders"] += r["orders"]
        m["spent"] += r["shipping"] or Decimal("0")
    for key, m in merged.items():
        m["spent"] += spent.get(key, Decimal("0"))
    return sorted(merged.values(), key=lambda m: (-m["orders"], -m["spent"]))[:limit]


def top_products(date_from, date_to, limit=10):
    orders = _orders(date_from, date_to)
    rows = (OrderItem.objects.filter(order__in=orders)
            .values("product_id", "product__name")
            .annotate(qty=Sum("quantity"), revenue=Sum(line_total()))
            .order_by("-qty", "-revenue")[:limit])
    return [{"product_id": r["product_id"], "name": r["product__name"], "quantity": r["qty"],
             "revenue": r["revenue"]} for r in rows]


def payments_summary(date_from, date_to):
    start, end = _bounds(date_from, date_to)
    rows = (Payment.objects.filter(created__gte=start, created__lt=end)
            .values("kind", "method", "status").annotate(count=Count("id"), amount=Sum("amount"))
            .order_by("kind", "method", "status"))
    result = [{"kind": r["kind"], "kind_label": Payment.Kind(r["kind"]).label,
               "method": r["method"], "method_label": Payment.Method(r["method"]).label,
               "status": r["status"], "status_label": Payment.Result(r["status"]).label,
               "count": r["count"], "amount": r["amount"]} for r in rows]
    card = [r for r in result if r["method"] == Payment.Method.CARD and r["kind"] == Payment.Kind.CHARGE]
    refunds = [r for r in result if r["kind"] == Payment.Kind.REFUND]
    tries = sum(r["count"] for r in card)
    failed = sum(r["count"] for r in card if r["status"] == Payment.Result.FAILED)
    return {"rows": result, "card_attempts": tries, "card_failed": failed,
            "refunds_count": sum(r["count"] for r in refunds),
            "refunds_amount": sum((r["amount"] for r in refunds), Decimal("0")),
            "card_failure_rate": round(100 * failed / tries, 1) if tries else 0.0}


def orders_by_status(date_from, date_to):
    counts = dict(_orders(date_from, date_to, revenue_only=False).values("status")
                  .annotate(n=Count("id")).values_list("status", "n"))
    return [{"status": s, "label": label, "count": counts.get(s, 0)} for s, label in Order.Status.choices]
