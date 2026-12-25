"""
Dvofaktorska prijava (2FA) za administratore.

Administrator (superuser ili grupa „Administrator”) posle lozinke mora da unese i 6-cifreni kod
iz aplikacije za autentifikaciju (Google Authenticator, Microsoft Authenticator, Aegis...).
Kod se pravi po standardu TOTP (RFC 6238): telefon i server dele tajni ključ, a kod zavisi od
tog ključa i trenutnog vremena, pa važi samo 30 sekundi. Ukradena lozinka zato nije dovoljna.

Tok:
  1. prva prijava: /nalog/2fa/podesi/ – QR kod, potvrda prvim kodom, 8 rezervnih kodova
  2. svaka sledeća prijava: /nalog/2fa/ – unos koda (ili jednog rezervnog koda)
  3. dok kod nije unet, AdminTwoFactorMiddleware ne pušta administratora ni na jednu stranicu
     (admin, izveštaji, API preko sesije); API token se izdaje samo uz ispravan kod (polje otp).

Pogrešni kodovi se usporavaju: posle svake greške uređaj čeka duže (django-otp throttling),
a isti TOTP kod ne može da se iskoristi dvaput.
"""
from base64 import b32encode
from io import BytesIO

import segno
from django import forms
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.cache import never_cache
from django_otp import devices_for_user
from django_otp import login as otp_login
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.authtoken.models import Token

from .roles import is_admin_role

BACKUP_CODES = 8
DEFAULT_NEXT = "/admin/"
# Putanje dostupne i pre unosa koda: sam 2FA korak, odjava i statički fajlovi
EXEMPT_PREFIXES = ("/nalog/2fa/", "/nalog/odjava/", "/admin/logout/", "/static/", "/media/", "/health/")


def requires_2fa(user):
    return user.is_authenticated and is_admin_role(user)


def has_confirmed_totp(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).exists()


def match_code(user, code):
    """Vraća uređaj koji prihvata kod (TOTP ili rezervni kod), inače None. Rezervni kod se troši."""
    code = (code or "").replace(" ", "").strip().lower()
    if not code:
        return None
    for device in devices_for_user(user, confirmed=True):
        if device.verify_token(code):
            return device
    return None


def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return DEFAULT_NEXT


def _url(name, next_url):
    return f"{reverse(name)}?{urlencode({'next': next_url})}"


class AdminTwoFactorMiddleware:
    """Administrator koji nije uneo kod ne može da pristupi ničemu osim 2FA koraka i odjave."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (user is not None and requires_2fa(user) and not user.is_verified()
                and not request.path.startswith(EXEMPT_PREFIXES)):
            if request.path.startswith("/api/"):
                return JsonResponse({"detail": "Potrebna je dvofaktorska prijava administratora."}, status=403)
            name = "2fa_verify" if has_confirmed_totp(user) else "2fa_setup"
            return redirect(_url(name, request.get_full_path()))
        return self.get_response(request)


class CodeForm(forms.Form):
    code = forms.CharField(label="Kod", max_length=16,
                           widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric",
                                                         "autofocus": True}))


def _new_backup_codes(user):
    device, _ = StaticDevice.objects.get_or_create(user=user, name="Rezervni kodovi", defaults={"confirmed": True})
    device.token_set.all().delete()
    codes = [StaticToken.random_token() for _ in range(BACKUP_CODES)]
    StaticToken.objects.bulk_create(StaticToken(device=device, token=c) for c in codes)
    return codes


def _pending_device(user):
    return (TOTPDevice.objects.filter(user=user, confirmed=False).first()
            or TOTPDevice.objects.create(user=user, name="Aplikacija za autentifikaciju", confirmed=False))


@never_cache
@login_required
def setup(request):
    user = request.user
    if not requires_2fa(user):
        return redirect("account")
    if has_confirmed_totp(user):
        return redirect(_url("2fa_verify", _safe_next(request)))
    device = _pending_device(user)
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if device.verify_token(form.cleaned_data["code"].replace(" ", "")):
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            TOTPDevice.objects.filter(user=user, confirmed=False).delete()
            Token.objects.filter(user=user).delete()  # API tokeni izdati pre 2FA više ne važe
            codes = _new_backup_codes(user)
            otp_login(request, device)
            return render(request, "accounts/2fa_backup.html", {"codes": codes, "next": _safe_next(request)})
        form.add_error("code", "Kod nije ispravan ili je istekao. Sačekajte novi kod i pokušajte ponovo.")
    secret = b32encode(device.bin_key).decode()
    return render(request, "accounts/2fa_setup.html", {
        "form": form, "next": _safe_next(request),
        "secret": " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))})


@never_cache
@login_required
def setup_qr(request):
    """QR kod kao SVG slika (posebna adresa, pa CSP ne mora da dozvoli ništa novo)."""
    user = request.user
    if not requires_2fa(user) or has_confirmed_totp(user):
        return HttpResponse(status=404)
    buf = BytesIO()
    segno.make(_pending_device(user).config_url, error="m").save(buf, kind="svg", scale=6, border=2,
                                                                  light="#ffffff", xmldecl=False)
    return HttpResponse(buf.getvalue(), content_type="image/svg+xml")


@never_cache
@login_required
def verify(request):
    user = request.user
    if not requires_2fa(user) or user.is_verified():
        return redirect(_safe_next(request))
    if not has_confirmed_totp(user):
        return redirect(_url("2fa_setup", _safe_next(request)))
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        device = match_code(user, form.cleaned_data["code"])
        if device is not None:
            otp_login(request, device)
            return redirect(_safe_next(request))
        form.add_error("code", "Kod nije ispravan. Posle svakog pogrešnog koda morate da sačekate malo duže.")
    return render(request, "accounts/2fa_verify.html", {"form": form, "next": _safe_next(request)})
