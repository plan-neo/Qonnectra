"""Admin of the coordination app."""

from django.contrib.gis import admin

from .models import ConstructionSite, DistanceRule, Incident, IncidentEvent


@admin.register(DistanceRule)
class DistanceRuleAdmin(admin.ModelAdmin):
    list_display = ("utility_a", "utility_b", "min_distance", "note")


@admin.register(ConstructionSite)
class ConstructionSiteAdmin(admin.GISModelAdmin):
    list_display = ("name", "project", "status", "start_date", "end_date")
    list_filter = ("project", "status")


class IncidentEventInline(admin.TabularInline):
    model = IncidentEvent
    extra = 0


@admin.register(Incident)
class IncidentAdmin(admin.GISModelAdmin):
    list_display = ("title", "project", "utility", "priority", "status", "reported_at")
    list_filter = ("project", "utility", "priority", "status")
    inlines = [IncidentEventInline]
