"""Models of the district heating network (Wärmenetz).

The heating network lives next to the fibre, water and sewer networks in the
same projects. It consists of

* pipes: usually a pair of supply and return pipe (Vor- und Rücklauf) drawn
  as one line, with network level, pipe system (e.g. pre-insulated bonded
  pipe), nominal diameter and insulation series,
* fittings on the pipes: shut-off valves, drains, vents, compensators, leak
  detection points, ...,
* structures: heating plants and CHP units (feeding the network), heat
  storage, pumping stations, pressure maintenance, manholes,
* substations (Hausübergabestationen) at the buildings, with connected load
  and heat meter.

Topology: pipes meet at their end points; a fitting splits the pipe it sits
on, so every valve lies on a pipe end point (same rules as the water network).
"""

import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.contrib.gis.db.models.functions import Transform
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.api.models import Address, AttributesStatus, Flags, Projects

SRID = int(settings.DEFAULT_SRID)


class HeatPipeSystem(models.Model):
    """Pipe system, e.g. pre-insulated bonded steel pipe (KMR) or flexible pipe."""

    pipe_system = models.TextField(_("Pipe system"), unique=True)

    class Meta:
        db_table = "heat_pipe_system"
        verbose_name = _("Heat pipe system")
        verbose_name_plural = _("Heat pipe systems")
        ordering = ["pipe_system"]

    def __str__(self):
        return self.pipe_system


class HeatFittingType(models.Model):
    """Type of a fitting. ``is_valve`` marks fittings that can shut off a pipe."""

    fitting_type = models.TextField(_("Fitting type"), unique=True)
    is_valve = models.BooleanField(
        _("Can shut off"),
        default=False,
        help_text=_("Used as a boundary by the shut-off simulation"),
    )

    class Meta:
        db_table = "heat_fitting_type"
        verbose_name = _("Heat fitting type")
        verbose_name_plural = _("Heat fitting types")
        ordering = ["fitting_type"]

    def __str__(self):
        return self.fitting_type


class HeatStructureType(models.Model):
    """Type of a structure. ``is_source`` marks structures that feed heat in."""

    structure_type = models.TextField(_("Structure type"), unique=True)
    is_source = models.BooleanField(
        _("Feeds the network"),
        default=False,
        help_text=_("Heating plants, CHP units and feed points supply the network"),
    )

    class Meta:
        db_table = "heat_structure_type"
        verbose_name = _("Heat structure type")
        verbose_name_plural = _("Heat structure types")
        ordering = ["structure_type"]

    def __str__(self):
        return self.structure_type


class HeatFeature(models.Model):
    """Fields shared by all heating network features."""

    uuid = models.UUIDField(default=uuid.uuid4, primary_key=True)
    name = models.TextField(_("Name"), null=True, blank=True)
    status = models.ForeignKey(
        AttributesStatus,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Status"),
    )
    year = models.IntegerField(_("Year of construction"), null=True, blank=True)
    comment = models.TextField(_("Comment"), null=True, blank=True)
    project = models.ForeignKey(
        Projects, on_delete=models.CASCADE, related_name="+", verbose_name=_("Project")
    )
    flag = models.ForeignKey(
        Flags,
        on_delete=models.CASCADE,
        default=1,  # type: ignore[arg-type]
        related_name="+",
        verbose_name=_("Flag"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name or str(self.uuid)


class HeatPipe(HeatFeature):
    """A heating pipe; by default the supply and return pair in one trench."""

    class Level(models.TextChoices):
        MAIN = "main", _("Main pipe")
        DISTRIBUTION = "distribution", _("Distribution pipe")
        SERVICE = "service", _("House connection pipe")

    class Medium(models.TextChoices):
        PAIR = "pair", _("Supply and return")
        SUPPLY = "supply", _("Supply")
        RETURN = "return", _("Return")

    level = models.CharField(
        _("Network level"),
        max_length=20,
        choices=Level.choices,
        default=Level.DISTRIBUTION,
    )
    medium = models.CharField(
        _("Conductor"), max_length=10, choices=Medium.choices, default=Medium.PAIR
    )
    pipe_system = models.ForeignKey(
        HeatPipeSystem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Pipe system"),
    )
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    insulation_series = models.IntegerField(
        _("Insulation series"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(3)],
    )
    supply_temperature = models.IntegerField(
        _("Supply temperature (°C)"), null=True, blank=True
    )
    return_temperature = models.IntegerField(
        _("Return temperature (°C)"), null=True, blank=True
    )
    pressure_stage = models.IntegerField(
        _("Pressure stage (PN)"), null=True, blank=True
    )
    length = models.FloatField(_("Length"), default=0)
    geom = gis_models.LineStringField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.LineStringField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "heat_pipe"
        verbose_name = _("Heating pipe")
        verbose_name_plural = _("Heating pipes")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_heat_pipe_project"),
            gis_models.Index(fields=["geom"], name="idx_heat_pipe_geom"),
        ]

    def save(self, *args, **kwargs):
        """Keep the length in step with the geometry."""
        if self.geom:
            self.length = self.geom.length
        super().save(*args, **kwargs)


class HeatFitting(HeatFeature):
    """A fitting on a pipe: shut-off valve, drain, vent, compensator, ..."""

    fitting_type = models.ForeignKey(
        HeatFittingType, on_delete=models.PROTECT, verbose_name=_("Fitting type")
    )
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    normally_open = models.BooleanField(
        _("Normally open"),
        default=True,
        help_text=_("Closed valves separate the network in the shut-off simulation"),
    )
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "heat_fitting"
        verbose_name = _("Heat fitting")
        verbose_name_plural = _("Heat fittings")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_heat_fitting_project"),
            gis_models.Index(fields=["geom"], name="idx_heat_fitting_geom"),
        ]


class HeatStructure(HeatFeature):
    """A structure: heating plant, CHP, heat storage, pumping station, manhole, ..."""

    structure_type = models.ForeignKey(
        HeatStructureType, on_delete=models.PROTECT, verbose_name=_("Structure type")
    )
    capacity_kw = models.FloatField(_("Thermal capacity (kW)"), null=True, blank=True)
    volume_m3 = models.FloatField(_("Volume (m³)"), null=True, blank=True)
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "heat_structure"
        verbose_name = _("Heat structure")
        verbose_name_plural = _("Heat structures")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_heat_structure_project"),
            gis_models.Index(fields=["geom"], name="idx_heat_structure_geom"),
        ]


class HeatSubstation(HeatFeature):
    """A building's substation (Hausübergabestation) with connected load and heat meter."""

    class StationType(models.TextChoices):
        INDIRECT = "indirect", _("Indirect (heat exchanger)")
        DIRECT = "direct", _("Direct")

    address = models.ForeignKey(
        Address,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="heat_substations",
        verbose_name=_("Address"),
    )
    station_type = models.CharField(
        _("Station type"),
        max_length=10,
        choices=StationType.choices,
        default=StationType.INDIRECT,
    )
    connected_load_kw = models.FloatField(
        _("Connected load (kW)"), null=True, blank=True
    )
    meter_number = models.TextField(_("Heat meter number"), null=True, blank=True)
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "heat_substation"
        verbose_name = _("Substation")
        verbose_name_plural = _("Substations")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_heat_substation_project"),
            gis_models.Index(fields=["geom"], name="idx_heat_substation_geom"),
        ]
