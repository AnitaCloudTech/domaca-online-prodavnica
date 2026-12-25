from django.contrib.auth import views as auth_views
from django.urls import path

from core.security import RateLimitedAuthenticationForm

from . import twofactor, views

urlpatterns = [
    path("prijava/", auth_views.LoginView.as_view(authentication_form=RateLimitedAuthenticationForm), name="login"),
    path("odjava/", auth_views.LogoutView.as_view(), name="logout"),
    path("registracija/", views.register, name="register"),
    path("", views.account, name="account"),
    path("moji-podaci/", views.export_data, name="export_data"),
    path("2fa/", twofactor.verify, name="2fa_verify"),
    path("2fa/podesi/", twofactor.setup, name="2fa_setup"),
    path("2fa/qr.svg", twofactor.setup_qr, name="2fa_qr"),
]
