from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class RegisterForm(UserCreationForm):
    email = forms.EmailField(label="E-pošta", required=True)
    first_name = forms.CharField(label="Ime", max_length=60)
    last_name = forms.CharField(label="Prezime", max_length=60)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email"]


class DeleteAccountForm(forms.Form):
    password = forms.CharField(label="Lozinka (potvrda brisanja)", widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        if not self.user.check_password(self.cleaned_data["password"]):
            raise forms.ValidationError("Lozinka nije tačna.")
        return self.cleaned_data["password"]
