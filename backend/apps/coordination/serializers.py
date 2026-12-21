"""Serializers of the coordination app."""

from rest_framework import serializers

from .models import DistanceRule


class DistanceRuleSerializer(serializers.ModelSerializer):
    """A minimum distance between two utilities."""

    class Meta:
        model = DistanceRule
        fields = ["id", "utility_a", "utility_b", "min_distance", "note"]
