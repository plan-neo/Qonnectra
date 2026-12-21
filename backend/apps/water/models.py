"""Models of the water network (Wassernetz).

The water network lives next to the fibre network in the same projects. It
consists of pipes (mains, transport and service pipes), fittings on the pipes
(valves, hydrants, air valves, ...), structures (manholes, pumping stations,
reservoirs, ...) and service connections at the buildings.

Topology: pipes meet at their end points. A fitting splits the pipe it sits on
(see :func:`apps.water.services.split_pipe_at`), so every valve lies on a pipe
end point and can be used as a boundary by the shut-off simulation.
"""

import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.contrib.gis.db.models.functions import Transform
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.api.models import Address, AttributesStatus, Flags, Projects

SRID = int(settings.DEFAULT_SRID)


class WaterPipeMaterial(models.Model):
    """Pipe material, e.g. PE-HD or ductile cast iron (GGG)."""

    material = models.TextField(_("Material"), unique=True)

    class Meta:
        db_table = "water_pipe_material"
        verbose_name = _("Water pipe material")
        verbose_name_plural = _("Water pipe materials")
        ordering = ["material"]

    def __str__(self):
        return self.material


class WaterFittingType(models.Model):
    """Type of a fitting. ``is_valve`` marks fittings that can shut off a pipe."""

    fitting_type = models.TextField(_("Fitting type"), unique=True)
    is_valve = models.BooleanField(
        _("Can shut off"),
        default=False,
        help_text=_("Used as a boundary by the shut-off simulation"),
    )

    class Meta:
        db_table = "water_fitting_type"
        verbose_name = _("Water fitting type")
        verbose_name_plural = _("Water fitting types")
        ordering = ["fitting_type"]

    def __str__(self):
        return self.fitting_type


class WaterStructureType(models.Model):
    """Type of a structure, e.g. manhole, pumping station or reservoir."""

    structure_type = models.TextField(_("Structure type"), unique=True)
    is_source = models.BooleanField(
        _("Feeds the network"),
        default=False,
        help_text=_("Reservoirs, waterworks and pumping stations supply the network"),
    )

    class Meta:
        db_table = "water_structure_type"
        verbose_name = _("Water structure type")
        verbose_name_plural = _("Water structure types")
        ordering = ["structure_type"]

    def __str__(self):
        return self.structure_type


class WaterFeature(models.Model):
    """Fields shared by all water network features."""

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


class WaterPipe(WaterFeature):
    """A water pipe between two end points."""

    class Function(models.TextChoices):
        TRANSPORT = "transport", _("Transport main")
        DISTRIBUTION = "distribution", _("Distribution main")
        SERVICE = "service", _("Service pipe")

    function = models.CharField(
        _("Function"),
        max_length=20,
        choices=Function.choices,
        default=Function.DISTRIBUTION,
    )
    material = models.ForeignKey(
        WaterPipeMaterial,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Material"),
    )
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    pressure_zone = models.TextField(_("Pressure zone"), null=True, blank=True)
    length = models.FloatField(_("Length"), default=0)
    geom = gis_models.LineStringField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.LineStringField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "water_pipe"
        verbose_name = _("Water pipe")
        verbose_name_plural = _("Water pipes")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_water_pipe_project"),
            gis_models.Index(fields=["geom"], name="idx_water_pipe_geom"),
        ]

    def save(self, *args, **kwargs):
        """Keep the length in step with the geometry."""
        if self.geom:
            self.length = self.geom.length
        super().save(*args, **kwargs)


class WaterFitting(WaterFeature):
    """A fitting on a pipe: valve, hydrant, air valve, ..."""

    fitting_type = models.ForeignKey(
        WaterFittingType, on_delete=models.PROTECT, verbose_name=_("Fitting type")
    )
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    normally_open = models.BooleanField(
        _("Normally open"),
        default=True,
        help_text=_("Closed valves separate the network in the shut-off simulation"),
    )
    last_operated = models.DateField(
        _("Last operated"),
        null=True,
        blank=True,
        help_text=_("Date of the last operation/inspection (Armaturenwartung)"),
    )
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "water_fitting"
        verbose_name = _("Water fitting")
        verbose_name_plural = _("Water fittings")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_water_fitting_project"),
            gis_models.Index(fields=["geom"], name="idx_water_fitting_geom"),
        ]


class WaterStructure(WaterFeature):
    """A structure: manhole, pumping station, reservoir, pressure reducing station, ..."""

    structure_type = models.ForeignKey(
        WaterStructureType, on_delete=models.PROTECT, verbose_name=_("Structure type")
    )
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "water_structure"
        verbose_name = _("Water structure")
        verbose_name_plural = _("Water structures")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_water_structure_project"),
            gis_models.Index(fields=["geom"], name="idx_water_structure_geom"),
        ]


class WaterServiceConnection(WaterFeature):
    """A building's service connection with its water meter."""

    address = models.ForeignKey(
        Address,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="water_connections",
        verbose_name=_("Address"),
    )
    meter_number = models.TextField(_("Meter number"), null=True, blank=True)
    meter_location = models.TextField(_("Meter location"), null=True, blank=True)
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "water_service_connection"
        verbose_name = _("Water service connection")
        verbose_name_plural = _("Water service connections")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_water_conn_project"),
            gis_models.Index(fields=["geom"], name="idx_water_conn_geom"),
        ]
