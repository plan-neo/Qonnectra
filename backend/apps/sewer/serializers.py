"""Serializers of the sewer network API.

Geometries travel as GeoJSON in EPSG:3857 (the map's projection) and are
stored in the project SRID.
"""

from rest_framework import serializers

from apps.api.models import Address
from apps.water.serializers import Geometry3857Field

from .models import (
    SewerDamage,
    SewerManhole,
    SewerMaterial,
    SewerPipe,
    SewerServiceConnection,
    SewerStructure,
    SewerStructureType,
    SewerSystem,
)

COMMON = [
    "uuid",
    "name",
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


def address_label(address) -> str | None:
    """Street and house number of an address."""
    if address is None:
        return None
    return (
        f"{address.street} {address.housenumber}{address.house_number_suffix or ''}, "
        f"{address.zip_code} {address.city}"
    )


class SewerFeatureSerializer(serializers.ModelSerializer):
    """Common fields; ``status_name`` is a read-only helper."""

    status_name = serializers.CharField(
        source="status.status", read_only=True, default=None
    )

    class Meta:
        read_only_fields = ["uuid", "created_at", "updated_at"]


class SewerPipeSerializer(SewerFeatureSerializer):
    """Sewer (Haltung)."""

    geometry = Geometry3857Field("LineString", source="geom")
    material_name = serializers.CharField(
        source="material.material", read_only=True, default=None
    )
    manhole_upstream_name = serializers.CharField(
        source="manhole_upstream.name", read_only=True, default=None
    )
    manhole_downstream_name = serializers.CharField(
        source="manhole_downstream.name", read_only=True, default=None
    )

    class Meta(SewerFeatureSerializer.Meta):
        model = SewerPipe
        fields = COMMON + [
            "system",
            "pipe_type",
            "material",
            "material_name",
            "diameter_dn",
            "invert_start",
            "invert_end",
            "slope",
            "condition_class",
            "inspection_date",
            "manhole_upstream",
            "manhole_upstream_name",
            "manhole_downstream",
            "manhole_downstream_name",
            "length",
        ]
        read_only_fields = SewerFeatureSerializer.Meta.read_only_fields + [
            "length",
            "slope",
            "manhole_upstream",
            "manhole_downstream",
        ]


class SewerManholeSerializer(SewerFeatureSerializer):
    """Manhole."""

    geometry = Geometry3857Field("Point", source="geom")
    material_name = serializers.CharField(
        source="material.material", read_only=True, default=None
    )
    depth = serializers.FloatField(read_only=True)

    class Meta(SewerFeatureSerializer.Meta):
        model = SewerManhole
        fields = COMMON + [
            "system",
            "material",
            "material_name",
            "diameter_dn",
            "cover_level",
            "invert_level",
            "depth",
        ]


class SewerServiceConnectionSerializer(SewerFeatureSerializer):
    """House connection sewer."""

    geometry = Geometry3857Field("LineString", source="geom")
    material_name = serializers.CharField(
        source="material.material", read_only=True, default=None
    )
    address = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(), allow_null=True, required=False
    )
    address_label = serializers.SerializerMethodField()

    class Meta(SewerFeatureSerializer.Meta):
        model = SewerServiceConnection
        fields = COMMON + [
            "system",
            "material",
            "material_name",
            "address",
            "address_label",
            "diameter_dn",
            "inspection_chamber",
            "length",
        ]
        read_only_fields = SewerFeatureSerializer.Meta.read_only_fields + ["length"]

    def get_address_label(self, obj) -> str | None:
        """Street and house number of the linked address."""
        return address_label(obj.address)


class SewerStructureSerializer(SewerFeatureSerializer):
    """Special structure."""

    geometry = Geometry3857Field("Point", source="geom")
    structure_type_name = serializers.CharField(
        source="structure_type.structure_type", read_only=True
    )
    is_outlet = serializers.BooleanField(
        source="structure_type.is_outlet", read_only=True
    )

    class Meta(SewerFeatureSerializer.Meta):
        model = SewerStructure
        fields = COMMON + [
            "structure_type",
            "structure_type_name",
            "is_outlet",
            "volume_m3",
        ]


class SewerDamageSerializer(SewerFeatureSerializer):
    """Damage on a sewer."""

    geometry = Geometry3857Field("Point", source="geom")
    pipe_name = serializers.CharField(source="pipe.name", read_only=True, default=None)

    class Meta(SewerFeatureSerializer.Meta):
        model = SewerDamage
        fields = COMMON + [
            "pipe",
            "pipe_name",
            "code",
            "condition_class",
            "position",
            "inspection_date",
        ]
        read_only_fields = SewerFeatureSerializer.Meta.read_only_fields + [
            "pipe",
            "position",
        ]


class LookupSerializer(serializers.Serializer):
    """Choice lists for the sewer forms."""

    materials = serializers.SerializerMethodField()
    structure_types = serializers.SerializerMethodField()
    systems = serializers.SerializerMethodField()
    pipe_types = serializers.SerializerMethodField()
    damage_codes = serializers.SerializerMethodField()

    def get_materials(self, _obj):
        """Materials."""
        return [{"id": m.id, "label": m.material} for m in SewerMaterial.objects.all()]

    def get_structure_types(self, _obj):
        """Structure types with their outlet flag."""
        return [
            {"id": t.id, "label": t.structure_type, "is_outlet": t.is_outlet}
            for t in SewerStructureType.objects.all()
        ]

    def get_systems(self, _obj):
        """Sewer systems."""
        return [{"id": v, "label": str(label)} for v, label in SewerSystem.choices]

    def get_pipe_types(self, _obj):
        """Sewer types."""
        return [
            {"id": v, "label": str(label)} for v, label in SewerPipe.PipeType.choices
        ]

    def get_damage_codes(self, _obj):
        """Damage main codes (DIN EN 13508-2)."""
        return [{"id": v, "label": str(label)} for v, label in SewerDamage.Code.choices]
