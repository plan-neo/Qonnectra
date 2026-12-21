"""Django application configuration for the sewer network app."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SewerConfig(AppConfig):
    """Sewer network documentation (Abwasser): sewers, manholes, house connections, structures, damages."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sewer"
    verbose_name = _("Sewer network")
