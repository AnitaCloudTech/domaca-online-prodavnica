from .models import Page, SiteSettings


def shop_settings(request):
    return {
        "shop": SiteSettings.load(),
        "footer_pages": Page.objects.filter(in_footer=True).only("title", "slug"),
    }
