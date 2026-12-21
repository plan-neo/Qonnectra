"""API of the cross-utility coordination (mounted at ``/api/v1/coordination/``)."""

from django.db import DatabaseError
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.guards import audit, is_timeout, statement_timeout
from apps.api.permissions import RoleBasedPermission

from . import services
from .models import DistanceRule
from .serializers import DistanceRuleSerializer


def _project(request):
    try:
        return int(request.query_params.get("project", ""))
    except ValueError:
        return None


def _flag(value) -> bool:
    return str(value or "").lower() in ("1", "true", "yes")


def _bad(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


ANALYSIS_TIMEOUT = 60


def _timeout_response():
    return Response(
        {"error": "analysis took too long, reduce the distance or the project size"},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


class CoLocationView(APIView):
    """Shared sections of the reference network with the other networks."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "coordinationanalysis"

    def get(self, request):
        project = _project(request)
        if project is None:
            return _bad("project is required")
        params = request.query_params
        reference = params.get("reference", "fiber")
        if reference not in services.SOURCES:
            return _bad("unknown reference utility")
        partners = [p for p in params.get("partners", "").split(",") if p] or None
        try:
            distance = min(max(float(params.get("distance", 2)), 0.1), 50)
        except ValueError:
            return _bad("distance must be a number")
        if partners and any(p not in services.SOURCES for p in partners):
            return _bad("unknown partner utility")
        planned = _flag(params.get("planned_only"))
        try:
            with statement_timeout(ANALYSIS_TIMEOUT):
                result = services.co_location(
                    project,
                    reference,
                    partners,
                    distance,
                    planned,
                    _flag(params.get("include_service")),
                )
        except DatabaseError as exc:
            if not is_timeout(exc):
                raise
            return _timeout_response()
        return Response(result)


class CollisionView(APIView):
    """Lines closer than the minimum distance of their utilities."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "coordinationanalysis"

    def get(self, request):
        project = _project(request)
        if project is None:
            return _bad("project is required")
        try:
            min_parallel = min(
                max(float(request.query_params.get("min_parallel", 2)), 0), 1000
            )
        except ValueError:
            return _bad("min_parallel must be a number")
        try:
            with statement_timeout(ANALYSIS_TIMEOUT):
                result = services.collisions(
                    project,
                    min_parallel,
                    _flag(request.query_params.get("include_service")),
                )
        except DatabaseError as exc:
            if not is_timeout(exc):
                raise
            return _timeout_response()
        result["rules"] = DistanceRuleSerializer(
            DistanceRule.objects.all(), many=True
        ).data
        return Response(result)


class DistanceRuleViewSet(viewsets.ModelViewSet):
    """Minimum distances between utilities (global settings)."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    serializer_class = DistanceRuleSerializer
    queryset = DistanceRule.objects.all()
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        rule = serializer.save()
        audit(
            self.request,
            "Mindestabstand geändert",
            rule=f"{rule.utility_a}-{rule.utility_b}",
            min_distance=rule.min_distance,
        )
