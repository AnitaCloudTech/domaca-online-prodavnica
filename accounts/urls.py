from django.contrib.auth import views as auth_views
from django.urls import path

from core.security import RateLimitedAuthenticationForm

from . import views

urlpatterns = [
    path("prijava/", auth_views.LoginView.as_view(authentication_form=RateLimitedAuthenticationForm), name="login"),
    path("odjava/", auth_views.LogoutView.as_view(), name="logout"),
    path("registracija/", views.register, name="register"),
    path("", views.account, name="account"),
    path("moji-podaci/", views.export_data, name="export_data"),
]
