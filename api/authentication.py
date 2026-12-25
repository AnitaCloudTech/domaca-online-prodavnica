from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from accounts.twofactor import has_confirmed_totp, requires_2fa


class TwoFactorTokenAuthentication(TokenAuthentication):
    """Kao TokenAuthentication, ali ne prihvata token administratora koji nema uključenu 2FA.

    Administratorski token se izdaje samo uz ispravan 2FA kod, a pri uključivanju 2FA stari tokeni
    se brišu; ova provera zatvara i slučaj tokena izdatog pre nego što je 2FA uvedena.
    """

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if requires_2fa(user) and not has_confirmed_totp(user):
            raise AuthenticationFailed("Administrator mora prvo da uključi dvofaktorsku prijavu na sajtu.")
        return user, token
