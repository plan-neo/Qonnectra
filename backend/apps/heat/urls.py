"""URL routes of the district heating network API (mounted at ``/api/v1/heat/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    HeatExtentView,
    HeatFittingViewSet,
    HeatLoadView,
    HeatLookupView,
    HeatMapView,
    HeatPipeViewSet,
    HeatShutoffView,
    HeatStructureViewSet,
    HeatSubstationViewSet,
)

router = DefaultRouter()
router.register("pipes", HeatPipeViewSet, basename="heat-pipe")
router.register("fittings", HeatFittingViewSet, basename="heat-fitting")
router.register("structures", HeatStructureViewSet, basename="heat-structure")
router.register("substations", HeatSubstationViewSet, basename="heat-substation")

urlpatterns = [
    path("map/", HeatMapView.as_view(), name="heat-map"),
    path("lookups/", HeatLookupView.as_view(), name="heat-lookups"),
    path("extent/", HeatExtentView.as_view(), name="heat-extent"),
    path("shutoff/", HeatShutoffView.as_view(), name="heat-shutoff"),
    path("load/", HeatLoadView.as_view(), name="heat-load"),
    path("", include(router.urls)),
]
