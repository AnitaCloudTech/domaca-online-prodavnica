from django.db.models import Count, Q

from .models import Category


def navigation(request):
    cats = Category.objects.annotate(n=Count("products", filter=Q(products__available=True))).filter(n__gt=0)
    return {"nav_categories": cats}
