from django.db import connection
from django.http import JsonResponse


class HealthCheckMiddleware:
    """
    /health/ odgovara pre provere Host zaglavlja, jer Docker i AWS proveravaju zdravlje preko
    localhost-a, koji u produkciji nije u ALLOWED_HOSTS. Proverava i vezu sa bazom.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/health/":
            try:
                connection.ensure_connection()
            except Exception:
                return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
            return JsonResponse({"status": "ok"})
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """
    Bezbednosna zaglavlja HTTP odgovora koja Django 5.2 ne postavlja sam:
    Content-Security-Policy (CSP), Permissions-Policy i Cross-Origin-Resource-Policy.
    CSP za sada dozvoljava inline skripte/stilove (šabloni ih koriste); u F3 se pooštrava nonce-ovima.
    """
    CSP = "; ".join([
        "default-src 'self'",
        "img-src 'self' data:",
        "style-src 'self' 'unsafe-inline'",
        "script-src 'self' 'unsafe-inline'",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])
    PERMISSIONS = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", self.PERMISSIONS)
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        return response
