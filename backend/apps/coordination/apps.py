"""Cross-utility coordination (Spartenübergreifend)."""

from django.apps import AppConfig


class CoordinationConfig(AppConfig):
    """Co-location, collision check, construction sites and incidents."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.coordination"
    verbose_name = "Spartenübergreifend"
