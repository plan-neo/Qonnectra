"""Django application configuration for the water network app."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class WaterConfig(AppConfig):
    """Water network documentation (Wassernetz): pipes, fittings, structures, service connections."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.water"
    verbose_name = _("Water network")
