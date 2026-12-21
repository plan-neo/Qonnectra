"""Models of the cross-utility coordination (Spartenübergreifend).

* :class:`DistanceRule` - minimum horizontal distance between two utilities,
  used by the collision check.
* :class:`ConstructionSite` - a construction site (Baumaßnahme) with area,
  utilities and time span, for the joint construction timeline.
* :class:`Incident` and :class:`IncidentEvent` - fault reports
  (Störungsmeldungen) with status and history.
"""

import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.contrib.gis.db.models.functions import Transform
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.api.models import Projects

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


class ConstructionSite(models.Model):
    """A construction site (Baumaßnahme) of one or more utilities."""

    class Status(models.TextChoices):
        PLANNED = "planned", _("Planned")
        ACTIVE = "active", _("In progress")
        DONE = "done", _("Completed")

    uuid = models.UUIDField(default=uuid.uuid4, primary_key=True)
    project = models.ForeignKey(Projects, on_delete=models.CASCADE, related_name="+")
    name = models.TextField(_("Name"))
    description = models.TextField(_("Description"), blank=True, default="")
    utilities = models.JSONField(_("Utilities"), default=list)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PLANNED
    )
    start_date = models.DateField(_("Start"))
    end_date = models.DateField(_("End"))
    company = models.TextField(_("Company"), blank=True, default="")
    geom = gis_models.PolygonField(_("Area"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PolygonField(srid=3857),
        db_persist=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "coordination_construction_site"
        ordering = ["start_date", "name"]
        indexes = [
            models.Index(fields=["project"], name="idx_coord_site_project"),
            gis_models.Index(fields=["geom"], name="idx_coord_site_geom"),
        ]

    def __str__(self):
        return self.name


class Incident(models.Model):
    """A fault report (Störungsmeldung)."""

    class Priority(models.TextChoices):
        LOW = "low", _("Low")
        MEDIUM = "medium", _("Medium")
        HIGH = "high", _("High")
        CRITICAL = "critical", _("Critical")

    class Status(models.TextChoices):
        NEW = "new", _("New")
        IN_PROGRESS = "in_progress", _("In progress")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    uuid = models.UUIDField(default=uuid.uuid4, primary_key=True)
    project = models.ForeignKey(Projects, on_delete=models.CASCADE, related_name="+")
    utility = models.CharField(max_length=10, choices=Utility.choices)
    category = models.CharField(_("Category"), max_length=40)
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW)
    title = models.TextField(_("Title"))
    description = models.TextField(_("Description"), blank=True, default="")
    address = models.TextField(_("Address"), blank=True, default="")
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reported_at = models.DateTimeField(_("Reported at"), default=timezone.now)
    resolved_at = models.DateTimeField(_("Resolved at"), null=True, blank=True)
    geom = gis_models.PointField(_("Location"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "coordination_incident"
        ordering = ["-reported_at"]
        indexes = [
            models.Index(fields=["project"], name="idx_coord_incident_project"),
            models.Index(fields=["status"], name="idx_coord_incident_status"),
            gis_models.Index(fields=["geom"], name="idx_coord_incident_geom"),
        ]

    def __str__(self):
        return self.title


class IncidentEvent(models.Model):
    """One entry in the history of an incident: a comment and/or status change."""

    uuid = models.UUIDField(default=uuid.uuid4, primary_key=True)
    incident = models.ForeignKey(
        Incident, on_delete=models.CASCADE, related_name="events"
    )
    created_at = models.DateTimeField(default=timezone.now)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    status = models.CharField(
        max_length=12, choices=Incident.Status.choices, blank=True, default=""
    )
    text = models.TextField(blank=True, default="")

    class Meta:
        db_table = "coordination_incident_event"
        ordering = ["created_at"]
