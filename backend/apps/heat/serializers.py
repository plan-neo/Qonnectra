"""Serializers of the district heating network API.

Geometries travel as GeoJSON in EPSG:3857 (the map's projection) and are
stored in the project SRID.
"""

from rest_framework import serializers

from apps.api.models import Address
from apps.water.serializers import Geometry3857Field

from .models import (
    HeatFitting,
    HeatFittingType,
    HeatPipe,
    HeatPipeSystem,
    HeatStructure,
    HeatStructureType,
    HeatSubstation,
)


class HeatFeatureSerializer(serializers.ModelSerializer):
    """Common fields; ``status_name`` and ``kind`` are read-only helpers."""

    status_name = serializers.CharField(
        source="status.status", read_only=True, default=None
    )

    class Meta:
        read_only_fields = ["uuid", "created_at", "updated_at"]


class HeatPipeSerializer(HeatFeatureSerializer):
    """Water pipe."""

    geometry = Geometry3857Field("LineString", source="geom")
    pipe_system_name = serializers.CharField(
        source="pipe_system.pipe_system", read_only=True, default=None
    )

    class Meta(HeatFeatureSerializer.Meta):
        model = HeatPipe
        fields = [
            "uuid",
            "name",
            "level",
            "medium",
            "pipe_system",
            "pipe_system_name",
            "diameter_dn",
            "insulation_series",
            "supply_temperature",
            "return_temperature",
            "pressure_stage",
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
        read_only_fields = HeatFeatureSerializer.Meta.read_only_fields + ["length"]


class HeatFittingSerializer(HeatFeatureSerializer):
    """Fitting on a pipe."""

    geometry = Geometry3857Field("Point", source="geom")
    fitting_type_name = serializers.CharField(
        source="fitting_type.fitting_type", read_only=True
    )
    is_valve = serializers.BooleanField(source="fitting_type.is_valve", read_only=True)

    class Meta(HeatFeatureSerializer.Meta):
        model = HeatFitting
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


class HeatStructureSerializer(HeatFeatureSerializer):
    """Structure."""

    geometry = Geometry3857Field("Point", source="geom")
    structure_type_name = serializers.CharField(
        source="structure_type.structure_type", read_only=True
    )
    is_source = serializers.BooleanField(
        source="structure_type.is_source", read_only=True
    )

    class Meta(HeatFeatureSerializer.Meta):
        model = HeatStructure
        fields = [
            "uuid",
            "name",
            "structure_type",
            "structure_type_name",
            "is_source",
            "capacity_kw",
            "volume_m3",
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


class HeatSubstationSerializer(HeatFeatureSerializer):
    """Substation with connected load and heat meter."""

    geometry = Geometry3857Field("Point", source="geom")
    address = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(), allow_null=True, required=False
    )
    address_label = serializers.SerializerMethodField()

    class Meta(HeatFeatureSerializer.Meta):
        model = HeatSubstation
        fields = [
            "uuid",
            "name",
            "address",
            "address_label",
            "station_type",
            "connected_load_kw",
            "meter_number",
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
    """Choice lists for the heat forms."""

    pipe_systems = serializers.SerializerMethodField()
    fitting_types = serializers.SerializerMethodField()
    structure_types = serializers.SerializerMethodField()
    levels = serializers.SerializerMethodField()
    media = serializers.SerializerMethodField()
    station_types = serializers.SerializerMethodField()

    def get_pipe_systems(self, _obj):
        """Pipe systems."""
        return [
            {"id": m.id, "label": m.pipe_system} for m in HeatPipeSystem.objects.all()
        ]

    def get_fitting_types(self, _obj):
        """Fitting types with their valve flag."""
        return [
            {"id": t.id, "label": t.fitting_type, "is_valve": t.is_valve}
            for t in HeatFittingType.objects.all()
        ]

    def get_structure_types(self, _obj):
        """Structure types."""
        return [
            {"id": t.id, "label": t.structure_type, "is_source": t.is_source}
            for t in HeatStructureType.objects.all()
        ]

    def get_levels(self, _obj):
        """Network levels."""
        return [{"id": v, "label": str(label)} for v, label in HeatPipe.Level.choices]

    def get_media(self, _obj):
        """Supply / return / pair."""
        return [{"id": v, "label": str(label)} for v, label in HeatPipe.Medium.choices]

    def get_station_types(self, _obj):
        """Substation types."""
        return [
            {"id": v, "label": str(label)}
            for v, label in HeatSubstation.StationType.choices
        ]
