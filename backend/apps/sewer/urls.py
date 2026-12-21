"""URL routes of the sewer network API (mounted at ``/api/v1/sewer/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    SewerDamageViewSet,
    SewerExtentView,
    SewerFlowView,
    SewerLookupView,
    SewerManholeViewSet,
    SewerMapView,
    SewerPipeViewSet,
    SewerServiceConnectionViewSet,
    SewerStructureViewSet,
)

router = DefaultRouter()
router.register("pipes", SewerPipeViewSet, basename="sewer-pipe")
router.register("manholes", SewerManholeViewSet, basename="sewer-manhole")
router.register(
    "connections", SewerServiceConnectionViewSet, basename="sewer-connection"
)
router.register("structures", SewerStructureViewSet, basename="sewer-structure")
router.register("damages", SewerDamageViewSet, basename="sewer-damage")

urlpatterns = [
    path("map/", SewerMapView.as_view(), name="sewer-map"),
    path("lookups/", SewerLookupView.as_view(), name="sewer-lookups"),
    path("extent/", SewerExtentView.as_view(), name="sewer-extent"),
    path("flow/", SewerFlowView.as_view(), name="sewer-flow"),
    path("", include(router.urls)),
]
