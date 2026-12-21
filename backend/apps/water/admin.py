"""Django admin for the water network."""

from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (
    WaterFitting,
    WaterFittingType,
    WaterPipe,
    WaterPipeMaterial,
    WaterServiceConnection,
    WaterStructure,
    WaterStructureType,
)

admin.site.register(WaterPipeMaterial)
admin.site.register(WaterStructureType)


@admin.register(WaterFittingType)
class WaterFittingTypeAdmin(admin.ModelAdmin):
    """Fitting types with their valve flag."""

    list_display = ("fitting_type", "is_valve")


class WaterFeatureAdmin(GISModelAdmin):
    """Shared list settings."""

    list_filter = ("project", "status")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(WaterPipe)
class WaterPipeAdmin(WaterFeatureAdmin):
    """Water pipes."""

    list_display = ("name", "function", "material", "diameter_dn", "length", "project")
    list_filter = ("project", "function", "material", "status")
    readonly_fields = ("length", "created_at", "updated_at")


@admin.register(WaterFitting)
class WaterFittingAdmin(WaterFeatureAdmin):
    """Fittings."""

    list_display = ("name", "fitting_type", "diameter_dn", "normally_open", "project")
    list_filter = ("project", "fitting_type", "normally_open", "status")


@admin.register(WaterStructure)
class WaterStructureAdmin(WaterFeatureAdmin):
    """Structures."""

    list_display = ("name", "structure_type", "project")


@admin.register(WaterServiceConnection)
class WaterServiceConnectionAdmin(WaterFeatureAdmin):
    """Service connections."""

    list_display = ("name", "address", "meter_number", "project")
    raw_id_fields = ("address",)
