from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.home, name="home"),
    path("proizvodi/", views.product_list, name="product_list"),
    path("kategorija/<slug:category_slug>/", views.product_list, name="product_list_by_category"),
    path("proizvod/<slug:slug>/", views.product_detail, name="product_detail"),
    path("zasluge/", views.credits, name="credits"),
]
