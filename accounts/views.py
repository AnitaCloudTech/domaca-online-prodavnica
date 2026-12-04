import json

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render

from .forms import DeleteAccountForm, RegisterForm
from .privacy import PERSONAL_DATA, DeletionBlocked, delete_account, export_user_data
from .roles import role_of


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Dobrodošli, {user.first_name}. Nalog je napravljen.")
            return redirect("shop:home")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


@login_required
def account(request):
    form = DeleteAccountForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            delete_account(request.user)
        except DeletionBlocked as e:
            messages.error(request, str(e))
            return redirect("account")
        logout(request)
        messages.success(request, "Vaš nalog i lični podaci su obrisani.")
        return redirect("shop:home")
    return render(request, "accounts/account.html", {
        "form": form, "role": role_of(request.user), "personal_data": PERSONAL_DATA})


@login_required
def export_data(request):
    data = json.dumps(export_user_data(request.user), ensure_ascii=False, indent=2)
    resp = HttpResponse(data, content_type="application/json; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="moji-podaci.json"'
    return resp
