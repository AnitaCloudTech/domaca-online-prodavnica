"""
Ograničenje pokušaja prijave (sajt i admin).
Posle MAX_FAILURES pogrešnih lozinki za isto korisničko ime sa iste IP adrese, prijava se
blokira na LOCK_MINUTES. Jedna IP adresa ima i ukupno ograničenje, za napade na više naloga.
"""
import hashlib

from django import forms
from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache

MAX_FAILURES = 5
MAX_FAILURES_PER_IP = 20
LOCK_MINUTES = 15


def client_ip(request):
    if request is None:
        return "unknown"
    header = getattr(settings, "CLIENT_IP_HEADER", "")
    if header:
        value = request.META.get("HTTP_" + header.upper().replace("-", "_"), "").strip()
        if value:
            return value
    if getattr(settings, "USE_X_REAL_IP", False) and request.META.get("HTTP_X_REAL_IP"):
        return request.META["HTTP_X_REAL_IP"]  # postavlja ga naš Nginx; aplikacija nije direktno dostupna
    return request.META.get("REMOTE_ADDR", "unknown")


def _key(*parts):
    return "login-fail:" + hashlib.sha256("|".join(parts).lower().encode()).hexdigest()


class RateLimitMixin:
    lock_message = (f"Previše neuspešnih pokušaja prijave. Iz bezbednosnih razloga prijava je privremeno "
                    f"blokirana. Pokušajte ponovo za {LOCK_MINUTES} minuta.")

    def clean(self):
        username = (self.cleaned_data.get("username") or "").strip()
        ip = client_ip(self.request)
        user_key, ip_key = _key(ip, username), _key(ip)
        if cache.get(user_key, 0) >= MAX_FAILURES or cache.get(ip_key, 0) >= MAX_FAILURES_PER_IP:
            raise forms.ValidationError(self.lock_message, code="locked")
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            for key in (user_key, ip_key):
                cache.add(key, 0, LOCK_MINUTES * 60)
                try:
                    cache.incr(key)
                except ValueError:
                    cache.set(key, 1, LOCK_MINUTES * 60)
            raise
        cache.delete(user_key)
        return cleaned


class RateLimitedAuthenticationForm(RateLimitMixin, AuthenticationForm):
    pass


class RateLimitedAdminAuthenticationForm(RateLimitMixin, AdminAuthenticationForm):
    pass
