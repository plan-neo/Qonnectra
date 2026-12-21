"""URL routes of the coordination app (mounted at ``/api/v1/coordination/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CollisionView,
    CoLocationView,
    DistanceRuleViewSet,
)

router = DefaultRouter()
router.register("rules", DistanceRuleViewSet, basename="coordination-rule")

urlpatterns = [
    path("co-location/", CoLocationView.as_view(), name="coordination-co-location"),
    path("collisions/", CollisionView.as_view(), name="coordination-collisions"),
    path("", include(router.urls)),
]
