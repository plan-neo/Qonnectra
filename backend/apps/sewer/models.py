"""Models of the sewer network (Abwasser).

The sewer network lives next to the fibre and water networks in the same
projects. It consists of

* sewers (Haltungen) between manholes, drawn in flow direction, with
  sewer system (foul, storm, combined), invert levels, slope and the
  condition class from the last CCTV inspection,
* manholes (Schächte) with cover and invert level,
* house connections (Anschlusskanäle) from a building to a sewer,
* special structures (pumping stations, storm overflow tanks, treatment plant),
* damages found by the inspection, as points on a sewer.

Topology: sewers meet at their end points; a manhole placed on a sewer splits
it (see :func:`apps.sewer.services.split_pipe_at`). The flow direction is the
direction of the line, used by the flow path analysis.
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


class SewerSystem(models.TextChoices):
    """Sewer system (Entwässerungssystem)."""

    FOUL = "foul", _("Foul water")
    STORM = "storm", _("Storm water")
    COMBINED = "combined", _("Combined water")


class SewerMaterial(models.Model):
    """Pipe and manhole material, e.g. vitrified clay or concrete."""

    material = models.TextField(_("Material"), unique=True)

    class Meta:
        db_table = "sewer_material"
        verbose_name = _("Sewer material")
        verbose_name_plural = _("Sewer materials")
        ordering = ["material"]

    def __str__(self):
        return self.material


class SewerStructureType(models.Model):
    """Type of a special structure. ``is_outlet`` marks where the network ends."""

    structure_type = models.TextField(_("Structure type"), unique=True)
    is_outlet = models.BooleanField(
        _("End of the network"),
        default=False,
        help_text=_("Treatment plants and outfalls end the flow path"),
    )

    class Meta:
        db_table = "sewer_structure_type"
        verbose_name = _("Sewer structure type")
        verbose_name_plural = _("Sewer structure types")
        ordering = ["structure_type"]

    def __str__(self):
        return self.structure_type


class SewerFeature(models.Model):
    """Fields shared by all sewer network features."""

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


def _system_field():
    return models.CharField(
        _("Sewer system"),
        max_length=20,
        choices=SewerSystem.choices,
        default=SewerSystem.COMBINED,
    )


def _material_field():
    return models.ForeignKey(
        SewerMaterial,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Material"),
    )


class SewerManhole(SewerFeature):
    """A manhole (Schacht) with cover and invert level."""

    system = _system_field()
    material = _material_field()
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    cover_level = models.FloatField(_("Cover level (m a.s.l.)"), null=True, blank=True)
    invert_level = models.FloatField(
        _("Invert level (m a.s.l.)"), null=True, blank=True
    )
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "sewer_manhole"
        verbose_name = _("Manhole")
        verbose_name_plural = _("Manholes")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_sewer_manhole_project"),
            gis_models.Index(fields=["geom"], name="idx_sewer_manhole_geom"),
        ]

    @property
    def depth(self) -> float | None:
        """Depth of the manhole: cover level minus invert level."""
        if self.cover_level is None or self.invert_level is None:
            return None
        return round(self.cover_level - self.invert_level, 2)


class SewerPipe(SewerFeature):
    """A sewer (Haltung), drawn from the upstream to the downstream end."""

    class PipeType(models.TextChoices):
        GRAVITY = "gravity", _("Gravity sewer")
        PRESSURE = "pressure", _("Pressure main")

    system = _system_field()
    pipe_type = models.CharField(
        _("Pipe type"),
        max_length=20,
        choices=PipeType.choices,
        default=PipeType.GRAVITY,
    )
    material = _material_field()
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    invert_start = models.FloatField(
        _("Invert level upstream (m a.s.l.)"), null=True, blank=True
    )
    invert_end = models.FloatField(
        _("Invert level downstream (m a.s.l.)"), null=True, blank=True
    )
    slope = models.FloatField(_("Slope (‰)"), null=True, blank=True)
    condition_class = models.IntegerField(
        _("Condition class"),
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
        help_text=_("0 = immediate action required … 5 = no defects (DWA-M 149-3)"),
    )
    inspection_date = models.DateField(_("Last inspection"), null=True, blank=True)
    manhole_upstream = models.ForeignKey(
        SewerManhole,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pipes_out",
        verbose_name=_("Upstream manhole"),
    )
    manhole_downstream = models.ForeignKey(
        SewerManhole,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pipes_in",
        verbose_name=_("Downstream manhole"),
    )
    length = models.FloatField(_("Length"), default=0)
    geom = gis_models.LineStringField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.LineStringField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "sewer_pipe"
        verbose_name = _("Sewer")
        verbose_name_plural = _("Sewers")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_sewer_pipe_project"),
            gis_models.Index(fields=["geom"], name="idx_sewer_pipe_geom"),
        ]

    def save(self, *args, **kwargs):
        """Keep length and slope in step with geometry and invert levels."""
        if self.geom:
            self.length = self.geom.length
        if (
            self.invert_start is not None
            and self.invert_end is not None
            and self.length > 0
        ):
            self.slope = round(
                (self.invert_start - self.invert_end) / self.length * 1000, 2
            )
        super().save(*args, **kwargs)


class SewerServiceConnection(SewerFeature):
    """A house connection sewer (Anschlusskanal) from a building to a sewer."""

    system = _system_field()
    material = _material_field()
    address = models.ForeignKey(
        Address,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sewer_connections",
        verbose_name=_("Address"),
    )
    diameter_dn = models.IntegerField(_("Nominal diameter (DN)"), null=True, blank=True)
    inspection_chamber = models.BooleanField(
        _("Inspection chamber on the property"), default=False
    )
    length = models.FloatField(_("Length"), default=0)
    geom = gis_models.LineStringField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.LineStringField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "sewer_service_connection"
        verbose_name = _("House connection sewer")
        verbose_name_plural = _("House connection sewers")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_sewer_conn_project"),
            gis_models.Index(fields=["geom"], name="idx_sewer_conn_geom"),
        ]

    def save(self, *args, **kwargs):
        """Keep the length in step with the geometry."""
        if self.geom:
            self.length = self.geom.length
        super().save(*args, **kwargs)


class SewerStructure(SewerFeature):
    """A special structure: pumping station, storm overflow tank, treatment plant, ..."""

    structure_type = models.ForeignKey(
        SewerStructureType, on_delete=models.PROTECT, verbose_name=_("Structure type")
    )
    volume_m3 = models.FloatField(_("Volume (m³)"), null=True, blank=True)
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "sewer_structure"
        verbose_name = _("Sewer structure")
        verbose_name_plural = _("Sewer structures")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_sewer_structure_project"),
            gis_models.Index(fields=["geom"], name="idx_sewer_structure_geom"),
        ]


class SewerDamage(SewerFeature):
    """A damage found by a CCTV inspection, located on a sewer (DIN EN 13508-2 main codes)."""

    class Code(models.TextChoices):
        DEFORMATION = "BAA", _("Deformation")
        CRACK = "BAB", _("Crack")
        FRACTURE = "BAC", _("Fracture / collapse")
        SURFACE = "BAF", _("Surface damage")
        CONNECTION = "BAH", _("Defective connection")
        JOINT = "BAJ", _("Displaced joint")
        ROOTS = "BBA", _("Roots")
        DEPOSITS = "BBC", _("Deposits")
        OBSTACLE = "BBE", _("Obstacle")
        INFILTRATION = "BBF", _("Infiltration")

    pipe = models.ForeignKey(
        SewerPipe,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="damages",
        verbose_name=_("Sewer"),
    )
    code = models.CharField(_("Damage code"), max_length=3, choices=Code.choices)
    condition_class = models.IntegerField(
        _("Condition class"),
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    position = models.FloatField(
        _("Position from upstream end (m)"), null=True, blank=True
    )
    inspection_date = models.DateField(_("Inspection date"), null=True, blank=True)
    geom = gis_models.PointField(_("Geometry"), srid=SRID)
    geom_3857 = models.GeneratedField(
        expression=Transform("geom", 3857),
        output_field=gis_models.PointField(srid=3857),
        db_persist=True,
    )

    class Meta:
        db_table = "sewer_damage"
        verbose_name = _("Sewer damage")
        verbose_name_plural = _("Sewer damages")
        ordering = ["name", "uuid"]
        indexes = [
            models.Index(fields=["project"], name="idx_sewer_damage_project"),
            gis_models.Index(fields=["geom"], name="idx_sewer_damage_geom"),
        ]
