"""Serializers of the coordination app; geometries travel as GeoJSON in EPSG:3857."""

import json

from django.contrib.gis.geos import GEOSException, GEOSGeometry
from rest_framework import serializers

from .models import (
    SRID,
    ConstructionSite,
    DistanceRule,
    Incident,
    IncidentEvent,
    Utility,
)

MAX_VERTICES = 5000
TEXT_LIMITS = {
    "name": 200,
    "title": 200,
    "company": 200,
    "address": 300,
    "description": 5000,
}


class GeometryField(serializers.Field):
    """GeoJSON (EPSG:3857) in and out, stored in the project SRID."""

    def __init__(self, geom_type: str, **kwargs):
        self.geom_type = geom_type
        super().__init__(source="geom", **kwargs)

    def to_representation(self, value):
        geom = value.transform(3857, clone=True)
        return json.loads(geom.geojson)

    def to_internal_value(self, data):
        try:
            geom = GEOSGeometry(json.dumps(data) if not isinstance(data, str) else data)
        except (GEOSException, ValueError, TypeError) as exc:
            raise serializers.ValidationError("Invalid GeoJSON geometry") from exc
        if geom.geom_type != self.geom_type:
            raise serializers.ValidationError(f"{self.geom_type} expected")
        if geom.num_coords > MAX_VERTICES:
            raise serializers.ValidationError(f"At most {MAX_VERTICES} vertices")
        geom.srid = 3857
        geom.transform(SRID)
        if not geom.valid:
            geom = geom.buffer(0)
            if geom.geom_type != self.geom_type:
                raise serializers.ValidationError("Invalid geometry")
        return geom


class DistanceRuleSerializer(serializers.ModelSerializer):
    """A minimum distance between two utilities."""

    class Meta:
        model = DistanceRule
        fields = ["id", "utility_a", "utility_b", "min_distance", "note"]


class ConstructionSiteSerializer(serializers.ModelSerializer):
    """A construction site with its area."""

    geometry = GeometryField("Polygon")
    utilities = serializers.ListField(
        child=serializers.ChoiceField(choices=Utility.choices), allow_empty=False
    )

    class Meta:
        model = ConstructionSite
        fields = [
            "uuid",
            "project",
            "name",
            "description",
            "utilities",
            "status",
            "start_date",
            "end_date",
            "company",
            "geometry",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["uuid", "created_at", "updated_at"]
        extra_kwargs = {
            k: {"max_length": v}
            for k, v in TEXT_LIMITS.items()
            if k != "title" and k != "address"
        }

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End before start"})
        return attrs


class IncidentEventSerializer(serializers.ModelSerializer):
    """One history entry of an incident."""

    user = serializers.SerializerMethodField()

    class Meta:
        model = IncidentEvent
        fields = ["uuid", "created_at", "user", "status", "text"]

    def get_user(self, obj):
        return obj.user.get_username() if obj.user else None


class IncidentSerializer(serializers.ModelSerializer):
    """A fault report with its history."""

    geometry = GeometryField("Point")
    events = IncidentEventSerializer(many=True, read_only=True)
    reported_by = serializers.SerializerMethodField()

    class Meta:
        model = Incident
        fields = [
            "uuid",
            "project",
            "utility",
            "category",
            "priority",
            "status",
            "title",
            "description",
            "address",
            "reported_by",
            "reported_at",
            "resolved_at",
            "geometry",
            "events",
        ]
        read_only_fields = ["uuid", "reported_by", "resolved_at", "events"]
        extra_kwargs = {
            k: {"max_length": v}
            for k, v in TEXT_LIMITS.items()
            if k in ("title", "address", "description")
        }

    def get_reported_by(self, obj):
        return obj.reported_by.get_username() if obj.reported_by else None
