"""Admin of the coordination app."""

from django.contrib.gis import admin

from .models import DistanceRule


@admin.register(DistanceRule)
class DistanceRuleAdmin(admin.ModelAdmin):
    list_display = ("utility_a", "utility_b", "min_distance", "note")
