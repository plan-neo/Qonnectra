"""Django admin for the district heating network."""

from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (
    HeatFitting,
    HeatFittingType,
    HeatPipe,
    HeatPipeSystem,
    HeatStructure,
    HeatStructureType,
    HeatSubstation,
)

admin.site.register(HeatPipeSystem)
admin.site.register(HeatStructureType)


@admin.register(HeatFittingType)
class HeatFittingTypeAdmin(admin.ModelAdmin):
    """Fitting types with their valve flag."""

    list_display = ("fitting_type", "is_valve")


class HeatFeatureAdmin(GISModelAdmin):
    """Shared list settings."""

    list_filter = ("project", "status")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(HeatPipe)
class HeatPipeAdmin(HeatFeatureAdmin):
    """Heating pipes."""

    list_display = (
        "name",
        "level",
        "medium",
        "pipe_system",
        "diameter_dn",
        "length",
        "project",
    )
    list_filter = ("project", "level", "medium", "pipe_system", "status")
    readonly_fields = ("length", "created_at", "updated_at")


@admin.register(HeatFitting)
class HeatFittingAdmin(HeatFeatureAdmin):
    """Fittings."""

    list_display = ("name", "fitting_type", "diameter_dn", "normally_open", "project")
    list_filter = ("project", "fitting_type", "normally_open", "status")


@admin.register(HeatStructure)
class HeatStructureAdmin(HeatFeatureAdmin):
    """Structures."""

    list_display = ("name", "structure_type", "capacity_kw", "project")


@admin.register(HeatSubstation)
class HeatSubstationAdmin(HeatFeatureAdmin):
    """Substations."""

    list_display = ("name", "address", "connected_load_kw", "meter_number", "project")
    raw_id_fields = ("address",)
