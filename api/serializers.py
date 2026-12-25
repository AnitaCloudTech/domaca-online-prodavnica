from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.roles import role_of
from orders.models import Order, OrderItem, OrderStatusChange, Payment
from shop.models import Category, Product


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class ProductSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(slug_field="slug", queryset=Category.objects.all())

    class Meta:
        model = Product
        fields = ["id", "name", "slug", "category", "producer", "description", "price", "stock", "available"]

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Cena mora biti veća od nule.")
        return value


class ProductStockSerializer(serializers.ModelSerializer):
    """Operater sme da menja samo lager i dostupnost."""

    class Meta:
        model = Product
        fields = ["id", "stock", "available"]


class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    cost = serializers.DecimalField(source="get_cost", max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ["product", "product_name", "price", "quantity", "cost"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "kind", "method", "amount", "status", "card_last4", "failure_reason", "transaction_id", "created"]


class StatusChangeSerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(source="changed_by.username", default=None, read_only=True)

    class Meta:
        model = OrderStatusChange
        fields = ["old_status", "new_status", "changed_by", "note", "created"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    history = StatusChangeSerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    items_cost = serializers.DecimalField(source="get_items_cost", max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(source="get_total_cost", max_digits=12, decimal_places=2, read_only=True)
    allowed_next = serializers.SerializerMethodField(help_text="Stanja u koja TRENUTNI korisnik sme da prevede porudžbinu")

    class Meta:
        model = Order
        fields = ["id", "status", "status_label", "payment_method", "first_name", "last_name", "email", "phone",
                  "address", "postal_code", "city", "note", "items", "items_cost", "shipping_cost", "total",
                  "payments", "history", "allowed_next", "created", "updated"]

    def get_allowed_next(self, obj) -> list[str]:
        from orders.services import available_actions
        return available_actions(self.context["request"].user, obj)


class OrderLineInput(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=100)


class OrderCreateSerializer(serializers.ModelSerializer):
    items = OrderLineInput(many=True, allow_empty=False)
    accept_terms = serializers.BooleanField(write_only=True)

    class Meta:
        model = Order
        fields = ["first_name", "last_name", "email", "phone", "address", "postal_code", "city", "note",
                  "payment_method", "items", "accept_terms"]

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError("Potrebno je prihvatiti uslove kupovine.")
        return value

    def validate_phone(self, value):
        if len([c for c in value if c.isdigit()]) < 8:
            raise serializers.ValidationError("Unesite ispravan broj telefona.")
        return value.strip()


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
    note = serializers.CharField(max_length=250, required=False, allow_blank=True)


class CardPaymentInput(serializers.Serializer):
    card_number = serializers.CharField(max_length=23, help_text="Test: 4242424242424242 (uspeh), 4000000000000002 (odbijena)")
    exp_month = serializers.IntegerField(min_value=1, max_value=12)
    exp_year = serializers.IntegerField(min_value=2000, max_value=2100)
    cvv = serializers.RegexField(r"^\d{3,4}$", write_only=True)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "password"]
        extra_kwargs = {"email": {"required": True}, "first_name": {"required": True}, "last_name": {"required": True}}

    def validate(self, attrs):
        validate_password(attrs["password"], User(**{k: v for k, v in attrs.items() if k != "password"}))
        return attrs

    def create(self, data):
        return User.objects.create_user(**data)


class LoginInput(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(style={"input_type": "password"})
    otp = serializers.CharField(required=False, allow_blank=True, max_length=16,
                                help_text="Obavezno za administratora: kod iz aplikacije za autentifikaciju (2FA).")


class MeSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role"]

    def get_role(self, obj) -> str:
        return role_of(obj)


class PasswordInput(serializers.Serializer):
    password = serializers.CharField(style={"input_type": "password"})
