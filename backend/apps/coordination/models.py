"""Models of the cross-utility coordination (Spartenübergreifend).

* :class:`DistanceRule` - minimum horizontal distance between two utilities,
  used by the collision check.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

SRID = int(getattr(settings, "DEFAULT_SRID", 25832))


class Utility(models.TextChoices):
    """The utilities (Sparten) documented in Qonnectra."""

    FIBER = "fiber", _("Fibre")
    WATER = "water", _("Water")
    SEWER = "sewer", _("Sewer")
    HEAT = "heat", _("District heating")


class DistanceRule(models.Model):
    """Minimum horizontal distance between two utilities (guide values)."""

    utility_a = models.CharField(max_length=10, choices=Utility.choices)
    utility_b = models.CharField(max_length=10, choices=Utility.choices)
    min_distance = models.FloatField(_("Minimum distance (m)"))
    note = models.TextField(_("Note"), blank=True, default="")

    class Meta:
        db_table = "coordination_distance_rule"
        ordering = ["utility_a", "utility_b"]
        constraints = [
            models.UniqueConstraint(
                fields=["utility_a", "utility_b"], name="unique_distance_rule"
            )
        ]

    def __str__(self):
        return f"{self.utility_a}-{self.utility_b}: {self.min_distance} m"
