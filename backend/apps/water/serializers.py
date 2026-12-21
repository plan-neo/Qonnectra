"""Serializers of the water network API.

Geometries travel as GeoJSON in EPSG:3857 (the map's projection) and are
stored in the project SRID.
"""

import json
from functools import lru_cache

from django.conf import settings
from django.contrib.gis.gdal import CoordTransform, SpatialReference
from django.contrib.gis.geos import GEOSException, GEOSGeometry
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.api.models import Address

from .models import (
    WaterFitting,
    WaterFittingType,
    WaterPipe,
    WaterPipeMaterial,
    WaterServiceConnection,
    WaterStructure,
    WaterStructureType,
)


@lru_cache(maxsize=8)
def _to_3857(srid: int) -> CoordTransform:
    """Reusable transformation; building one per feature is slow for large maps."""
    return CoordTransform(SpatialReference(srid), SpatialReference(3857))


class Geometry3857Field(serializers.Field):
    """GeoJSON geometry in EPSG:3857, stored in the project SRID."""

    def __init__(self, geom_type: str, **kwargs):
        self.geom_type = geom_type
        super().__init__(**kwargs)

    def to_representation(self, value):
        """Transform to EPSG:3857 GeoJSON."""
        if value.srid == 3857:
            return json.loads(value.geojson)
        return json.loads(value.transform(_to_3857(value.srid), clone=True).geojson)

    def to_internal_value(self, data):
        """Parse EPSG:3857 GeoJSON and transform to the project SRID."""
        try:
            geom = GEOSGeometry(json.dumps(data) if isinstance(data, dict) else data)
        except (GEOSException, ValueError, TypeError) as exc:
            raise serializers.ValidationError(_("Invalid geometry.")) from exc
        if geom.geom_type != self.geom_type:
            raise serializers.ValidationError(
                _("Expected a %(type)s geometry.") % {"type": self.geom_type}
            )
        # The contract is EPSG:3857; GeoJSON parsing may tag it as 4326.
        geom.srid = 3857
        geom.transform(int(settings.DEFAULT_SRID))
        if self.geom_type == "LineString" and geom.length < 0.1:
            raise serializers.ValidationError(_("The line is too short."))
        return geom


class WaterFeatureSerializer(serializers.ModelSerializer):
    """Common fields; ``status_name`` and ``kind`` are read-only helpers."""

    status_name = serializers.CharField(
        source="status.status", read_only=True, default=None
    )

    class Meta:
        read_only_fields = ["uuid", "created_at", "updated_at"]


class WaterPipeSerializer(WaterFeatureSerializer):
    """Water pipe."""

    geometry = Geometry3857Field("LineString", source="geom")
    material_name = serializers.CharField(
        source="material.material", read_only=True, default=None
    )
    function_label = serializers.CharField(
        source="get_function_display", read_only=True
    )

    class Meta(WaterFeatureSerializer.Meta):
        model = WaterPipe
        fields = [
            "uuid",
            "name",
            "function",
            "function_label",
            "material",
            "material_name",
            "diameter_dn",
            "pressure_zone",
            "status",
            "status_name",
            "year",
            "comment",
            "length",
            "geometry",
            "project",
            "flag",
            "created_at",
            "updated_at",
        ]
        read_only_fields = WaterFeatureSerializer.Meta.read_only_fields + ["length"]


class WaterFittingSerializer(WaterFeatureSerializer):
    """Fitting on a pipe."""

    geometry = Geometry3857Field("Point", source="geom")
    fitting_type_name = serializers.CharField(
        source="fitting_type.fitting_type", read_only=True
    )
    is_valve = serializers.BooleanField(source="fitting_type.is_valve", read_only=True)

    class Meta(WaterFeatureSerializer.Meta):
        model = WaterFitting
        fields = [
            "uuid",
            "name",
            "fitting_type",
            "fitting_type_name",
            "is_valve",
            "diameter_dn",
            "normally_open",
            "status",
            "status_name",
            "year",
            "comment",
            "geometry",
            "project",
            "flag",
            "created_at",
            "updated_at",
        ]


class WaterStructureSerializer(WaterFeatureSerializer):
    """Structure."""

    geometry = Geometry3857Field("Point", source="geom")
    structure_type_name = serializers.CharField(
        source="structure_type.structure_type", read_only=True
    )

    class Meta(WaterFeatureSerializer.Meta):
        model = WaterStructure
        fields = [
            "uuid",
            "name",
            "structure_type",
            "structure_type_name",
            "status",
            "status_name",
            "year",
            "comment",
            "geometry",
            "project",
            "flag",
            "created_at",
            "updated_at",
        ]


class WaterServiceConnectionSerializer(WaterFeatureSerializer):
    """Service connection with water meter."""

    geometry = Geometry3857Field("Point", source="geom")
    address = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(), allow_null=True, required=False
    )
    address_label = serializers.SerializerMethodField()

    class Meta(WaterFeatureSerializer.Meta):
        model = WaterServiceConnection
        fields = [
            "uuid",
            "name",
            "address",
            "address_label",
            "meter_number",
            "meter_location",
            "diameter_dn",
            "status",
            "status_name",
            "year",
            "comment",
            "geometry",
            "project",
            "flag",
            "created_at",
            "updated_at",
        ]

    def get_address_label(self, obj) -> str | None:
        """Street and house number of the linked address."""
        a = obj.address
        if a is None:
            return None
        return f"{a.street} {a.housenumber}{a.house_number_suffix or ''}, {a.zip_code} {a.city}"


class LookupSerializer(serializers.Serializer):
    """Choice lists for the water forms."""

    materials = serializers.SerializerMethodField()
    fitting_types = serializers.SerializerMethodField()
    structure_types = serializers.SerializerMethodField()
    functions = serializers.SerializerMethodField()

    def get_materials(self, _obj):
        """Pipe materials."""
        return [
            {"id": m.id, "label": m.material} for m in WaterPipeMaterial.objects.all()
        ]

    def get_fitting_types(self, _obj):
        """Fitting types with their valve flag."""
        return [
            {"id": t.id, "label": t.fitting_type, "is_valve": t.is_valve}
            for t in WaterFittingType.objects.all()
        ]

    def get_structure_types(self, _obj):
        """Structure types."""
        return [
            {"id": t.id, "label": t.structure_type}
            for t in WaterStructureType.objects.all()
        ]

    def get_functions(self, _obj):
        """Pipe functions."""
        return [
            {"id": value, "label": str(label)}
            for value, label in WaterPipe.Function.choices
        ]
