"""Django admin for the sewer network."""

from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (
    SewerDamage,
    SewerManhole,
    SewerMaterial,
    SewerPipe,
    SewerServiceConnection,
    SewerStructure,
    SewerStructureType,
)

admin.site.register(SewerMaterial)


@admin.register(SewerStructureType)
class SewerStructureTypeAdmin(admin.ModelAdmin):
    """Structure types with their outlet flag."""

    list_display = ("structure_type", "is_outlet")


class SewerFeatureAdmin(GISModelAdmin):
    """Shared list settings."""

    list_filter = ("project", "status")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(SewerPipe)
class SewerPipeAdmin(SewerFeatureAdmin):
    """Sewers."""

    list_display = (
        "name",
        "system",
        "pipe_type",
        "diameter_dn",
        "slope",
        "condition_class",
        "project",
    )
    list_filter = ("project", "system", "pipe_type", "condition_class", "status")
    readonly_fields = ("length", "slope", "created_at", "updated_at")
    raw_id_fields = ("manhole_upstream", "manhole_downstream")


@admin.register(SewerManhole)
class SewerManholeAdmin(SewerFeatureAdmin):
    """Manholes."""

    list_display = ("name", "system", "cover_level", "invert_level", "project")
    list_filter = ("project", "system", "status")


@admin.register(SewerServiceConnection)
class SewerServiceConnectionAdmin(SewerFeatureAdmin):
    """House connections."""

    list_display = ("name", "address", "system", "diameter_dn", "project")
    raw_id_fields = ("address",)


@admin.register(SewerStructure)
class SewerStructureAdmin(SewerFeatureAdmin):
    """Structures."""

    list_display = ("name", "structure_type", "volume_m3", "project")


@admin.register(SewerDamage)
class SewerDamageAdmin(SewerFeatureAdmin):
    """Damages."""

    list_display = ("name", "code", "condition_class", "pipe", "project")
    list_filter = ("project", "code", "condition_class")
    raw_id_fields = ("pipe",)
