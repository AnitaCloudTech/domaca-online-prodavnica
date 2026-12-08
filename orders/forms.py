from django import forms
from django.urls import reverse
from django.utils.html import format_html

from .models import Order


class OrderCreateForm(forms.ModelForm):
    accept_terms = forms.BooleanField(
        required=True,
        error_messages={"required": "Da biste poručili, potrebno je da prihvatite uslove kupovine."},
    )

    class Meta:
        model = Order
        fields = ["first_name", "last_name", "email", "phone", "address", "postal_code", "city", "note",
                  "payment_method"]
        widgets = {
            "payment_method": forms.RadioSelect,
            "note": forms.Textarea(attrs={"rows": 3, "placeholder": "Npr. pozvati pre dolaska, sprat, interfon…"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Ulica i broj, stan"}),
            "postal_code": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "postal-code"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["payment_method"].required = False
        self.fields["payment_method"].initial = Order.PaymentMethod.COD
        self.fields["accept_terms"].label = format_html(
            'Pročitao/la sam i prihvatam <a href="{}" target="_blank">uslove kupovine</a> i '
            '<a href="{}" target="_blank">politiku privatnosti</a>',
            reverse("core:page", args=["uslovi-kupovine"]), reverse("core:page", args=["privatnost"]))

    def clean_payment_method(self):
        # Ako kupac ništa ne izabere, podrazumevano je pouzeće
        return self.cleaned_data.get("payment_method") or Order.PaymentMethod.COD

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = [c for c in phone if c.isdigit()]
        if len(digits) < 8:
            raise forms.ValidationError("Unesite ispravan broj telefona, kurir vas zove pre isporuke.")
        return phone


class CardPaymentForm(forms.Form):
    """Podaci kartice za simulirano plaćanje. Ne čuvaju se: služe samo za jedan zahtev."""
    number = forms.CharField(label="Broj kartice", max_length=23,
                             widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "cc-number",
                                                           "placeholder": "4242 4242 4242 4242"}))
    exp_month = forms.IntegerField(label="Mesec isteka", min_value=1, max_value=12,
                                   widget=forms.NumberInput(attrs={"autocomplete": "cc-exp-month", "placeholder": "MM"}))
    exp_year = forms.IntegerField(label="Godina isteka", min_value=2000, max_value=2100,
                                  widget=forms.NumberInput(attrs={"autocomplete": "cc-exp-year", "placeholder": "GGGG"}))
    cvv = forms.RegexField(label="CVV", regex=r"^\d{3,4}$", error_messages={"invalid": "CVV ima 3 ili 4 cifre."},
                           widget=forms.PasswordInput(attrs={"inputmode": "numeric", "autocomplete": "cc-csc"}))
