"""URL routes of the water network API (mounted at ``/api/v1/water/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    WaterExtentView,
    WaterFittingViewSet,
    WaterLookupView,
    WaterMapView,
    WaterPipeViewSet,
    WaterServiceConnectionViewSet,
    WaterShutoffView,
    WaterStructureViewSet,
)

router = DefaultRouter()
router.register("pipes", WaterPipeViewSet, basename="water-pipe")
router.register("fittings", WaterFittingViewSet, basename="water-fitting")
router.register("structures", WaterStructureViewSet, basename="water-structure")
router.register(
    "connections", WaterServiceConnectionViewSet, basename="water-connection"
)

urlpatterns = [
    path("map/", WaterMapView.as_view(), name="water-map"),
    path("lookups/", WaterLookupView.as_view(), name="water-lookups"),
    path("extent/", WaterExtentView.as_view(), name="water-extent"),
    path("shutoff/", WaterShutoffView.as_view(), name="water-shutoff"),
    path("", include(router.urls)),
]
