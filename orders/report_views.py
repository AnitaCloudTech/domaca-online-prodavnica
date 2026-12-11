from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from accounts.roles import is_admin_role

from . import reports


def parse_period(params):
    """Čita ?od=GGGG-MM-DD&do=GGGG-MM-DD; neispravan ili prazan unos daje poslednjih 30 dana."""
    d_from, d_to = reports.default_period()
    try:
        if params.get("od"):
            d_from = date.fromisoformat(params["od"])
        if params.get("do"):
            d_to = date.fromisoformat(params["do"])
    except ValueError:
        d_from, d_to = reports.default_period()
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    return d_from, d_to


@login_required
def reports_page(request):
    if not is_admin_role(request.user):
        raise PermissionDenied
    d_from, d_to = parse_period(request.GET)
    group = request.GET.get("grupisanje", "dan")
    if group not in reports.TRUNC:
        group = "dan"
    return render(request, "orders/reports.html", {
        "d_from": d_from, "d_to": d_to, "group": group,
        "revenue": reports.revenue_by_period(d_from, d_to, group),
        "customers": reports.top_customers(d_from, d_to),
        "products": reports.top_products(d_from, d_to),
        "payments": reports.payments_summary(d_from, d_to),
        "statuses": reports.orders_by_status(d_from, d_to),
    })
