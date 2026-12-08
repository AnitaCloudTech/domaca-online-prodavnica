"""Mejlovi o porudžbinama. Greška u slanju se beleži u log, ali nikad ne obara porudžbinu."""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from core.models import SiteSettings

log = logging.getLogger(__name__)

STATUS_SUBJECTS = {
    "paid": "Porudžbina #{id} je plaćena",
    "return_requested": "Primili smo zahtev za povraćaj porudžbine #{id}",
    "returned": "Povraćaj za porudžbinu #{id} je završen",
    "confirmed": "Porudžbina #{id} je potvrđena",
    "shipped": "Porudžbina #{id} je poslata",
    "delivered": "Porudžbina #{id} je isporučena",
    "cancelled": "Porudžbina #{id} je otkazana",
}


def _send(subject, template, context, to, reply_to=None):
    if not to:
        return False
    try:
        text = render_to_string(f"emails/{template}.txt", context)
        html = render_to_string(f"emails/{template}.html", context)
        msg = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, to,
                                     reply_to=[reply_to] if reply_to else None)
        msg.attach_alternative(html, "text/html")
        msg.send()
        return True
    except Exception:  # SMTP nedostupan, pogrešna podešavanja...
        log.exception("Slanje mejla „%s” na %s nije uspelo", subject, to)
        return False


def _context(order, request=None):
    shop = SiteSettings.load()
    base = request.build_absolute_uri("/").rstrip("/") if request else ""
    return {"order": order, "items": list(order.items.select_related("product")), "shop": shop, "base_url": base}


def send_order_emails(order, request=None):
    ctx = _context(order, request)
    shop = ctx["shop"]
    _send(f"Primili smo porudžbinu #{order.id}", "order_confirmation", ctx, [order.email],
          reply_to=shop.contact_email or None)
    owner = shop.order_notification_email or settings.SHOP_OWNER_EMAIL
    if owner:
        _send(f"Nova porudžbina #{order.id}: {order.get_total_cost():.0f} RSD", "owner_new_order", ctx, [owner],
              reply_to=order.email)
    else:
        log.warning("Nije podešena e-pošta za obaveštenja o porudžbinama (admin → Podešavanja prodavnice)")


def notify_status_change(order):
    subject = STATUS_SUBJECTS.get(order.status)
    if subject:
        ctx = _context(order)
        _send(subject.format(id=order.id), "order_status", ctx, [order.email],
              reply_to=ctx["shop"].contact_email or None)
