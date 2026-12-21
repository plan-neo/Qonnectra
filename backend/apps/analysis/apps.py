"""Network analyses of the water, sewer and heat modules."""

from django.apps import AppConfig


class AnalysisConfig(AppConfig):
    """Analyses with a uniform result format for the map pages."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analysis"
    verbose_name = "Netzanalysen"
