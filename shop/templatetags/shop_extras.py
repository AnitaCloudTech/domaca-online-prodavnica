from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def rsd(value):
    """1200 -> '1.200 RSD' (srpski format: tačka za hiljade)."""
    try:
        amount = int(Decimal(value).quantize(Decimal("1")))
    except (InvalidOperation, TypeError, ValueError):
        return value
    return f"{amount:,}".replace(",", ".") + "\u00a0RSD"


@register.filter
def place(producer):
    """'Pčelarstvo Stojanović, Suva planina' -> 'Suva planina'."""
    return producer.rsplit(",", 1)[-1].strip() if producer and "," in producer else ""


@register.filter
def maker(producer):
    """'Pčelarstvo Stojanović, Suva planina' -> 'Pčelarstvo Stojanović'."""
    return producer.rsplit(",", 1)[0].strip() if producer else ""
