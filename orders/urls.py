from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("nova/", views.order_create, name="create"),
    path("hvala/<int:order_id>/", views.order_thanks, name="thanks"),
    path("moje/", views.my_orders, name="my_orders"),
    path("<int:order_id>/", views.order_detail, name="detail"),
    path("<int:order_id>/placanje/", views.order_pay, name="pay"),
    path("<int:order_id>/stanje/", views.order_change_status, name="change_status"),
]
