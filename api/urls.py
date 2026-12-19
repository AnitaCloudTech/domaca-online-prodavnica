from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("kategorije", views.CategoryViewSet, basename="category")
router.register("proizvodi", views.ProductViewSet, basename="product")
router.register("porudzbine", views.OrderViewSet, basename="order")

urlpatterns = [
    path("auth/token/", views.obtain_token, name="api-token"),
    path("auth/registracija/", views.register, name="api-register"),
    path("auth/ja/", views.MeView.as_view(), name="api-me"),
    path("auth/ja/podaci/", views.my_data, name="api-my-data"),
    path("izvestaji/promet/", views.RevenueReport.as_view(), name="api-report-revenue"),
    path("izvestaji/kupci/", views.CustomersReport.as_view(), name="api-report-customers"),
    path("izvestaji/proizvodi/", views.ProductsReport.as_view(), name="api-report-products"),
    path("izvestaji/placanja/", views.PaymentsReport.as_view(), name="api-report-payments"),
    path("schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("docs/", SpectacularSwaggerSplitView.as_view(url_name="api-schema"), name="api-docs"),
    path("", include(router.urls)),
]
