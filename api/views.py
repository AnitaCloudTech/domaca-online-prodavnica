
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from accounts.privacy import DeletionBlocked, delete_account, export_user_data
from accounts.roles import KUPAC, is_staff_role, role_of
from accounts.twofactor import has_confirmed_totp, match_code, requires_2fa
from core.security import RateLimitedAuthenticationForm
from orders import reports, services
from orders.emails import send_order_emails
from orders.models import Order
from orders.payments import CardDataError
from orders.report_views import parse_period
from shop.models import Category, Product

from . import serializers as s
from .permissions import IsAdministrator, ReadOnlyOrAdministrator

PERIOD_PARAMS = [
    OpenApiParameter("od", OpenApiTypes.DATE, description="Početak perioda (GGGG-MM-DD), podrazumevano pre 30 dana"),
    OpenApiParameter("do", OpenApiTypes.DATE, description="Kraj perioda (GGGG-MM-DD, uključivo), podrazumevano danas"),
]


def _error(exc):
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "error_dict") else {"detail": exc.messages}
        return Response(detail, status=status.HTTP_409_CONFLICT)
    raise exc


# ---------------- Autentifikacija i nalog ----------------

class LoginThrottle(AnonRateThrottle):
    scope = "login"


@extend_schema(tags=["Nalog"], request=s.LoginInput,
               responses={200: inline_serializer("TokenOut", {"token": serializers.CharField(),
                                                              "role": serializers.CharField()}),
                          400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def obtain_token(request):
    """Prijava: vraća token za zaglavlje `Authorization: Token <token>`. Posle 5 pogrešnih lozinki blokada 15 min.
    Administrator šalje i `otp`: 6-cifreni kod iz aplikacije za autentifikaciju (ili rezervni kod)."""
    data = s.LoginInput(data=request.data)
    data.is_valid(raise_exception=True)
    form = RateLimitedAuthenticationForm(request, data=data.validated_data)
    if not form.is_valid():
        return Response({"detail": form.non_field_errors()[0] if form.non_field_errors() else "Neispravni podaci."},
                        status=status.HTTP_400_BAD_REQUEST)
    user = form.get_user()
    if requires_2fa(user):  # administrator: posle lozinke i kod iz aplikacije za autentifikaciju
        if not has_confirmed_totp(user):
            return Response({"detail": "Administrator mora prvo da uključi dvofaktorsku prijavu na sajtu "
                                       "(/nalog/2fa/podesi/)."}, status=status.HTTP_403_FORBIDDEN)
        if match_code(user, data.validated_data.get("otp")) is None:
            return Response({"detail": "Za administratora je potreban ispravan kod iz aplikacije za "
                                       "autentifikaciju (polje otp)."}, status=status.HTTP_400_BAD_REQUEST)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "role": role_of(user)})


@extend_schema(tags=["Nalog"], request=s.RegisterSerializer,
               responses={201: inline_serializer("RegisterOut", {"token": serializers.CharField(),
                                                                 "user": s.MeSerializer()})})
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def register(request):
    """Registracija novog kupca. Lozinka se proverava Django validatorima i čuva kao heš (PBKDF2)."""
    ser = s.RegisterSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    user = ser.save()
    token = Token.objects.create(user=user)
    return Response({"token": token.key, "user": s.MeSerializer(user).data}, status=status.HTTP_201_CREATED)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Nalog"], responses=s.MeSerializer)
    def get(self, request):
        """Podaci o prijavljenom korisniku i njegovoj ulozi."""
        return Response(s.MeSerializer(request.user).data)

    @extend_schema(tags=["Nalog"], request=s.PasswordInput, responses={204: None, 400: OpenApiTypes.OBJECT,
                                                                       409: OpenApiTypes.OBJECT})
    def delete(self, request):
        """Brisanje naloga (pravo na brisanje). Traži lozinku; nije moguće dok je porudžbina u toku."""
        ser = s.PasswordInput(data=request.data)
        ser.is_valid(raise_exception=True)
        if not request.user.check_password(ser.validated_data["password"]):
            return Response({"password": ["Lozinka nije tačna."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            delete_account(request.user)
        except DeletionBlocked as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["Nalog"], responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_data(request):
    """Izvoz svih ličnih podataka korisnika (pravo na pristup / prenosivost)."""
    return Response(export_user_data(request.user))


# ---------------- Katalog ----------------

@extend_schema(tags=["Katalog"])
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = s.CategorySerializer
    permission_classes = [AllowAny]


@extend_schema(tags=["Katalog"])
class ProductViewSet(viewsets.ModelViewSet):
    """Čitanje svima. Operater menja lager (PATCH stock/available), administrator sve."""
    serializer_class = s.ProductSerializer
    permission_classes = [ReadOnlyOrAdministrator]

    def get_queryset(self):
        qs = Product.objects.select_related("category")
        if not is_staff_role(self.request.user):
            qs = qs.filter(available=True)
        if cat := self.request.query_params.get("kategorija"):
            qs = qs.filter(category__slug=cat)
        if q := self.request.query_params.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(producer__icontains=q))
        return qs

    def get_serializer_class(self):
        if self.request.method == "PATCH" and role_of(self.request.user) != "administrator":
            return s.ProductStockSerializer
        return s.ProductSerializer

    @extend_schema(parameters=[OpenApiParameter("kategorija", str), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


# ---------------- Porudžbine (glavni poslovni proces) ----------------

@extend_schema(tags=["Porudžbine"])
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                   viewsets.GenericViewSet):
    """
    Kupac vidi samo svoje porudžbine; operater i administrator vide sve.
    Tok: kreirana → plaćena (kartica) / potvrđena (pouzeće) → poslata → isporučena → zatvorena,
    uz otkazivanje i povraćaj. Nedozvoljen prelaz vraća 409, nedozvoljena uloga 403.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = s.OrderSerializer
    queryset = Order.objects.none()  # stvarni skup zavisi od uloge: get_queryset()

    def get_queryset(self):
        qs = Order.objects.prefetch_related("items__product", "payments", "history__changed_by")
        if not is_staff_role(self.request.user):
            qs = qs.filter(user=self.request.user)
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=Order.Status.values)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=s.OrderCreateSerializer, responses={201: s.OrderSerializer, 400: OpenApiTypes.OBJECT,
                                                               409: OpenApiTypes.OBJECT})
    def create(self, request, *args, **kwargs):
        """Kupac pravi porudžbinu. Cena se uzima iz baze, lager se umanjuje u transakciji."""
        if role_of(request.user) != KUPAC:
            raise PermissionDenied("Porudžbinu pravi kupac.")
        ser = s.OrderCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        lines = [services.Line(i["product"], i["quantity"]) for i in data.pop("items")]
        data.pop("accept_terms")
        order = Order(**data)
        try:
            services.place_order(order, lines, request.user)
        except services.OrderProblem as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)

        transaction.on_commit(lambda: send_order_emails(order, request))
        order = self.get_queryset().get(pk=order.pk)
        return Response(s.OrderSerializer(order, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=s.StatusInput, responses={200: s.OrderSerializer, 403: OpenApiTypes.OBJECT,
                                                     409: OpenApiTypes.OBJECT})
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        """Promena stanja uz validaciju prelaza i ovlašćenja uloge."""
        order = self.get_object()
        ser = s.StatusInput(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            services.change_status(order, ser.validated_data["status"], request.user, ser.validated_data.get("note", ""))
        except DjangoPermissionDenied as e:
            raise PermissionDenied(str(e))
        except DjangoValidationError as e:
            return _error(e)
        return Response(s.OrderSerializer(self.get_queryset().get(pk=order.pk), context={"request": request}).data)

    @extend_schema(request=s.CardPaymentInput,
                   responses={201: s.PaymentSerializer, 402: s.PaymentSerializer, 400: OpenApiTypes.OBJECT,
                              409: OpenApiTypes.OBJECT})
    @action(detail=True, methods=["post"], url_path="placanje")
    def pay(self, request, pk=None):
        """Simulirano plaćanje karticom. 201 = uspešno (porudžbina „plaćena”), 402 = odbijena transakcija."""
        order = self.get_object()
        ser = s.CardPaymentInput(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            payment = services.pay_with_card(order, request.user, d["card_number"], d["exp_month"], d["exp_year"], d["cvv"])
        except CardDataError as e:
            return Response({"card_number": [str(e)]}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoPermissionDenied as e:
            raise PermissionDenied(str(e))
        except DjangoValidationError as e:
            return _error(e)
        code = status.HTTP_201_CREATED if payment.status == payment.Result.SUCCESS else status.HTTP_402_PAYMENT_REQUIRED
        return Response(s.PaymentSerializer(payment).data, status=code)


# ---------------- Izveštaji (administrator) ----------------

class ReportView(generics.GenericAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = None


@extend_schema(tags=["Izveštaji"], parameters=PERIOD_PARAMS + [
    OpenApiParameter("grupisanje", str, enum=["dan", "nedelja", "mesec"])], responses=OpenApiTypes.OBJECT)
class RevenueReport(ReportView):
    def get(self, request):
        """Promet po periodu (proizvodi + dostava), samo realizovane porudžbine."""
        d_from, d_to = parse_period(request.query_params)
        group = request.query_params.get("grupisanje", "dan")
        return Response({"od": d_from, "do": d_to, **reports.revenue_by_period(d_from, d_to, group)})


@extend_schema(tags=["Izveštaji"], parameters=PERIOD_PARAMS, responses=OpenApiTypes.OBJECT)
class CustomersReport(ReportView):
    def get(self, request):
        """Najaktivniji kupci: broj porudžbina i potrošen iznos."""
        d_from, d_to = parse_period(request.query_params)
        return Response({"od": d_from, "do": d_to, "rows": reports.top_customers(d_from, d_to)})


@extend_schema(tags=["Izveštaji"], parameters=PERIOD_PARAMS, responses=OpenApiTypes.OBJECT)
class ProductsReport(ReportView):
    def get(self, request):
        """Najprodavaniji proizvodi: količina i prihod."""
        d_from, d_to = parse_period(request.query_params)
        return Response({"od": d_from, "do": d_to, "rows": reports.top_products(d_from, d_to)})


@extend_schema(tags=["Izveštaji"], parameters=PERIOD_PARAMS, responses=OpenApiTypes.OBJECT)
class PaymentsReport(ReportView):
    def get(self, request):
        """Uspešne i odbijene transakcije po načinu plaćanja, sa stopom odbijanja kartica."""
        d_from, d_to = parse_period(request.query_params)
        return Response({"od": d_from, "do": d_to, **reports.payments_summary(d_from, d_to),
                         "po_stanju": reports.orders_by_status(d_from, d_to)})
