"""Django application configuration for the district heating network app."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class HeatConfig(AppConfig):
    """District heating documentation (Wärmenetz): pipes, fittings, structures, substations."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.heat"
    verbose_name = _("District heating network")
