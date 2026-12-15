from django.urls import path

from . import views

app_name = "cart"

urlpatterns = [
    path("", views.cart_detail, name="detail"),
    path("dodaj/<int:product_id>/", views.cart_add, name="add"),
    path("ukloni/<int:product_id>/", views.cart_remove, name="remove"),
]
