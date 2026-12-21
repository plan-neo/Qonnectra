"""API of the cross-utility coordination (mounted at ``/api/v1/coordination/``)."""

from django.db import DatabaseError
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.guards import audit, is_timeout, statement_timeout
from apps.api.permissions import RoleBasedPermission

from . import services
from .models import ConstructionSite, DistanceRule, Incident, IncidentEvent
from .serializers import (
    ConstructionSiteSerializer,
    DistanceRuleSerializer,
    IncidentEventSerializer,
    IncidentSerializer,
)

CATEGORIES = {
    "fiber": [
        "Kabelschaden",
        "Rohrschaden",
        "Ausfall Hausanschluss",
        "Ausfall Verteiler",
        "Sonstiges",
    ],
    "water": [
        "Rohrbruch",
        "Leckage",
        "Druckabfall",
        "Trübung/Qualität",
        "Armatur defekt",
        "Sonstiges",
    ],
    "sewer": [
        "Verstopfung",
        "Rückstau",
        "Einsturz/Absackung",
        "Geruch",
        "Schachtdeckel",
        "Sonstiges",
    ],
    "heat": [
        "Leckage",
        "Druckabfall",
        "Temperatur zu niedrig",
        "Station defekt",
        "Sonstiges",
    ],
}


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


class ProjectScopedViewSet(viewsets.ModelViewSet):
    """Lists filtered by ``?project=``; deletions go to the audit log."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    pagination_class = None

    def perform_destroy(self, instance):
        audit(
            self.request,
            f"{instance._meta.verbose_name} gelöscht",
            uuid=str(instance.pk),
            name=str(instance),
            project=instance.project_id,
        )
        instance.delete()

    def get_queryset(self):
        queryset = self.queryset.all()
        project = _project(self.request)
        if project is not None:
            queryset = queryset.filter(project_id=project)
        return queryset


class ConstructionSiteViewSet(ProjectScopedViewSet):
    """Construction sites (Baumaßnahmen)."""

    serializer_class = ConstructionSiteSerializer
    queryset = ConstructionSite.objects.all()

    @action(detail=False, methods=["get"])
    def overview(self, request):
        """Affected lines, open incidents and conflicting sites per site."""
        project = _project(request)
        if project is None:
            return _bad("project is required")
        return Response(services.site_overview(project))


class IncidentViewSet(ProjectScopedViewSet):
    """Fault reports (Störungsmeldungen)."""

    serializer_class = IncidentSerializer
    queryset = Incident.objects.select_related("reported_by").prefetch_related(
        "events__user"
    )

    def perform_create(self, serializer):
        incident = serializer.save(reported_by=self.request.user)
        IncidentEvent.objects.create(
            incident=incident, user=self.request.user, status=incident.status, text=""
        )

    def perform_update(self, serializer):
        before = self.get_object().status
        incident = serializer.save()
        if incident.status != before:
            self._status_changed(incident, before, "")

    def _status_changed(self, incident, before, text):
        if incident.status in (Incident.Status.RESOLVED, Incident.Status.CLOSED):
            if not incident.resolved_at:
                incident.resolved_at = timezone.now()
                incident.save(update_fields=["resolved_at"])
        elif incident.resolved_at:
            incident.resolved_at = None
            incident.save(update_fields=["resolved_at"])
        IncidentEvent.objects.create(
            incident=incident, user=self.request.user, status=incident.status, text=text
        )

    @action(detail=True, methods=["post"])
    def events(self, request, pk=None):
        """Add a comment and/or change the status."""
        incident = self.get_object()
        text = str(request.data.get("text") or "").strip()[:5000]
        new_status = str(request.data.get("status") or "")
        if new_status and new_status not in Incident.Status.values:
            return _bad("unknown status")
        if not text and (not new_status or new_status == incident.status):
            return _bad("text or a new status is required")
        if new_status and new_status != incident.status:
            before = incident.status
            incident.status = new_status
            incident.save(update_fields=["status"])
            self._status_changed(incident, before, text)
        else:
            IncidentEvent.objects.create(
                incident=incident, user=request.user, text=text
            )
        incident.refresh_from_db()
        return Response(IncidentSerializer(incident).data)

    @action(detail=False, methods=["get"])
    def categories(self, request):
        """Categories per utility."""
        return Response(CATEGORIES)


__all__ = ["IncidentEventSerializer"]
