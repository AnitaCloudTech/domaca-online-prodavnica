"""Podešavanja projekta. Sve osetljive vrednosti dolaze iz environment varijabli (.env)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-nesiguran-kljuc-promeni-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
if not DEBUG and SECRET_KEY.startswith("dev-only"):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("DJANGO_SECRET_KEY nije postavljen u .env – produkcija ne sme da radi sa razvojnim ključem.")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost,http://127.0.0.1").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "core",
    "shop",
    "cart",
    "orders",
    "accounts",
    "api",
]

MIDDLEWARE = [
    "core.middleware.HealthCheckMiddleware",  # mora biti prvi: odgovara pre provere Host zaglavlja
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",              # user.is_verified(): da li je unet 2FA kod
    "accounts.twofactor.AdminTwoFactorMiddleware",      # administrator bez koda ne može dalje
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cart.context_processors.cart",
                "shop.context_processors.navigation",
                "core.context_processors.shop_settings",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Baza: PostgreSQL ako je POSTGRES_HOST zadat (Docker / AWS RDS), inače SQLite (brzo testiranje bez Dockera)
if os.environ.get("POSTGRES_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "prodavnica"),
            "USER": os.environ.get("POSTGRES_USER", "prodavnica"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ["POSTGRES_HOST"],
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "sr-latn"
TIME_ZONE = "Europe/Belgrade"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Manifest (keširanje sa hash-om) samo u produkciji; u razvoju i testovima obično skladište
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
                    else "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
OTP_TOTP_ISSUER = "Domaća radnja"  # naziv koji se prikazuje u aplikaciji za autentifikaciju
LOGIN_REDIRECT_URL = "shop:home"
LOGOUT_REDIRECT_URL = "shop:home"

CART_SESSION_ID = "cart"

# Keš u bazi: deli se između svih Gunicorn procesa (potrebno za brojanje neuspešnih prijava)
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "django_cache"},
}

# ---------- REST API ----------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "api.authentication.TwoFactorTokenAuthentication",   # Authorization: Token <ključ> (+2FA za admina)
        "rest_framework.authentication.SessionAuthentication",  # isti nalog u pregledaču (+CSRF)
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle",
                                 "rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "120/min", "user": "600/min", "login": "20/min"},
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Domaća radnja – REST API",
    "DESCRIPTION": (
        "API online prodavnice: katalog, porudžbine (stanja i prelazi), simulirano plaćanje, izveštaji.\n\n"
        "Prijava: `POST /api/auth/token/` → u zaglavlje dodati `Authorization: Token <token>` "
        "(dugme **Authorize**, šema `tokenAuth`, vrednost `Token <token>`).\n\n"
        "Uloge: **kupac**, **operater**, **administrator**."
    ),
    "VERSION": "1.0.0 (MVP)",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "OrderStatusEnum": "orders.models.Order.Status",
        "PaymentResultEnum": "orders.models.Payment.Result",
        "PaymentMethodEnum": "orders.models.Payment.Method",
    },
}

# Nginx postavlja X-Real-IP; uključeno samo u produkciji, gde aplikacija nije direktno dostupna
USE_X_REAL_IP = env_bool("DJANGO_USE_X_REAL_IP", False)
# Iza platforme kao Render (Cloudflare ispred): zaglavlje sa stvarnom IP adresom kupca, npr. "True-Client-IP".
# NIKAD X-Forwarded-For: Render ga ne briše, nego samo dopisuje, pa ga napadač može lažirati.
CLIENT_IP_HEADER = os.environ.get("DJANGO_CLIENT_IP_HEADER", "").strip()
# Slike proizvoda preko Django-a kad ispred nema Nginx-a (Render). Za malu prodavnicu je dovoljno.
SERVE_MEDIA = env_bool("DJANGO_SERVE_MEDIA", False)

# E-pošta: u razvoju se mejlovi ispisuju u log (make logs), u produkciji idu preko SMTP-a (npr. AWS SES)
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Domaća radnja <prodavnica@localhost>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Rezervna adresa za obaveštenja o porudžbinama, ako nije podešena u adminu
SHOP_OWNER_EMAIL = os.environ.get("SHOP_OWNER_EMAIL", "")

# Bezbednosna zaglavlja (važe i lokalno, da se vide u razvoju i testovima)
SECURE_CONTENT_TYPE_NOSNIFF = True                     # X-Content-Type-Options: nosniff
X_FRAME_OPTIONS = "DENY"                               # zaštita od clickjacking-a
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Bezbednost u produkciji
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
    if env_bool("DJANGO_SECURE_COOKIES", False):  # samo iza HTTPS-a
        # godinu dana (Mozilla Observatory traži najmanje 6 meseci); poddomeni ne postoje, pa ih uključujemo
        SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", 60 * 60 * 24 * 365))
        SECURE_HSTS_INCLUDE_SUBDOMAINS = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO")},
}
