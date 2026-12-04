"""
Uloge u aplikaciji:

    KUPAC          – svaki registrovan korisnik bez posebne grupe: poručuje, plaća, otkazuje svoju
                     novu porudžbinu, traži povraćaj, vidi samo svoje porudžbine.
    OPERATER       – grupa „Operater”: obrađuje porudžbine (potvrda, slanje, isporuka, povraćaj),
                     menja lager; nema pristup izveštajima ni korisnicima.
    ADMINISTRATOR  – grupa „Administrator” ili superuser: sve što i operater, plus izveštaji za
                     menadžment, proizvodi/kategorije, podešavanja i korisnici.
"""
KUPAC = "kupac"
OPERATER = "operater"
ADMINISTRATOR = "administrator"

GROUP_OPERATER = "Operater"
GROUP_ADMINISTRATOR = "Administrator"

# Dozvole Django admina po grupi (app_label, model) -> akcije
GROUP_PERMISSIONS = {
    GROUP_OPERATER: {
        ("orders", "order"): ["view", "change"],
        ("orders", "orderitem"): ["view"],
        ("orders", "orderstatuschange"): ["view"],
        ("orders", "payment"): ["view"],
        ("shop", "product"): ["view", "change"],
        ("shop", "category"): ["view"],
    },
    GROUP_ADMINISTRATOR: {
        ("orders", "order"): ["view", "add", "change", "delete"],
        ("orders", "orderitem"): ["view", "add", "change", "delete"],
        ("orders", "orderstatuschange"): ["view"],
        ("orders", "payment"): ["view"],
        ("shop", "product"): ["view", "add", "change", "delete"],
        ("shop", "category"): ["view", "add", "change", "delete"],
        ("core", "sitesettings"): ["view", "change"],
        ("core", "page"): ["view", "add", "change", "delete"],
        ("auth", "user"): ["view", "change"],
    },
}


def role_of(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return ADMINISTRATOR
    names = {g.name for g in user.groups.all()}
    if GROUP_ADMINISTRATOR in names:
        return ADMINISTRATOR
    if GROUP_OPERATER in names:
        return OPERATER
    return KUPAC


def is_staff_role(user):
    return role_of(user) in (OPERATER, ADMINISTRATOR)


def is_admin_role(user):
    return role_of(user) == ADMINISTRATOR


def ensure_groups(**kwargs):
    """Pravi grupe i dodeljuje im dozvole (poziva se posle svake migracije)."""
    from django.contrib.auth.models import Group, Permission
    from django.contrib.contenttypes.models import ContentType

    for group_name, perms in GROUP_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        wanted = []
        for (app_label, model), actions in perms.items():
            try:
                ct = ContentType.objects.get(app_label=app_label, model=model)
            except ContentType.DoesNotExist:
                continue
            wanted += list(Permission.objects.filter(content_type=ct,
                                                     codename__in=[f"{a}_{model}" for a in actions]))
        group.permissions.set(wanted)


def assign_role(user, role):
    """Postavlja ulogu korisniku (grupa + is_staff za pristup adminu)."""
    from django.contrib.auth.models import Group

    ensure_groups()
    user.groups.remove(*Group.objects.filter(name__in=[GROUP_OPERATER, GROUP_ADMINISTRATOR]))
    if role == OPERATER:
        user.groups.add(Group.objects.get(name=GROUP_OPERATER))
    elif role == ADMINISTRATOR:
        user.groups.add(Group.objects.get(name=GROUP_ADMINISTRATOR))
    user.is_staff = role in (OPERATER, ADMINISTRATOR) or user.is_superuser
    user.save(update_fields=["is_staff"])
    return user
