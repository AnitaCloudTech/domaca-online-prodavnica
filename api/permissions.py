from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.roles import is_admin_role, is_staff_role


class IsAdministrator(BasePermission):
    message = "Potrebna je uloga administratora."

    def has_permission(self, request, view):
        return is_admin_role(request.user)


class IsOperaterOrAdmin(BasePermission):
    message = "Potrebna je uloga operatera ili administratora."

    def has_permission(self, request, view):
        return is_staff_role(request.user)


class ReadOnlyOrAdministrator(BasePermission):
    """Katalog: čitanje svima, izmene samo administratoru (operater menja lager kroz PATCH)."""
    message = "Izmena kataloga je dozvoljena samo operateru (lager) i administratoru."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if request.method == "PATCH":
            return is_staff_role(request.user)
        return is_admin_role(request.user)
