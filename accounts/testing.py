"""Pomoćne funkcije za testove u kojima učestvuje administrator (2FA)."""
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice


def totp_device(user):
    return TOTPDevice.objects.create(user=user, name="test", confirmed=True)


def current_code(device):
    t = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
    return str(t.token()).zfill(device.digits)


def login_verified(client, user):
    """Prijavi korisnika i označi sesiju kao potvrđenu drugim faktorom."""
    device = TOTPDevice.objects.filter(user=user, confirmed=True).first() or totp_device(user)
    client.force_login(user)
    session = client.session
    session[DEVICE_ID_SESSION_KEY] = device.persistent_id
    session.save()
    return device
