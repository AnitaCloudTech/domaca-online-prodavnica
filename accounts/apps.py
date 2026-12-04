from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "accounts"
    verbose_name = "Nalozi"

    def ready(self):
        from .roles import ensure_groups

        # accounts nema modele, pa se signal vezuje za sve aplikacije (grupe se prave idempotentno)
        post_migrate.connect(lambda sender, **kw: ensure_groups(), weak=False,
                             dispatch_uid="accounts_ensure_groups")
