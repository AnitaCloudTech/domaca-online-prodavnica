from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve as media_serve

from core.security import RateLimitedAdminAuthenticationForm
from core.sitemaps import sitemaps
from core.views import robots_txt
from orders.report_views import reports_page


def health(request):
    return JsonResponse({"status": "ok"})


admin.site.site_header = "Domaća radnja – administracija"
admin.site.site_title = "Domaća radnja"
admin.site.index_title = "Upravljanje prodavnicom"
admin.site.login_form = RateLimitedAdminAuthenticationForm

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("robots.txt", robots_txt, name="robots"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("info/", include("core.urls", namespace="core")),
    path("nalog/", include("accounts.urls")),
    path("api/", include("api.urls")),
    path("izvestaji/", reports_page, name="reports"),
    path("korpa/", include("cart.urls", namespace="cart")),
    path("porudzbine/", include("orders.urls", namespace="orders")),
    path("", include("shop.urls", namespace="shop")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    # Render nema Nginx: slike proizvoda služi Django (serve proverava putanju, ne izlazi iz MEDIA_ROOT)
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", media_serve, {"document_root": settings.MEDIA_ROOT})]
