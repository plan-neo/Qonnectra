"""Django application configuration for the network information export (Netzauskunft)."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class NetinfoConfig(AppConfig):
    """Export of all utility networks as GeoJSON with QGIS styles (Netzauskunft)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.netinfo"
    verbose_name = _("Network information export")
