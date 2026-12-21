"""API of the network information export (Netzauskunft)."""

import json
import re

from django.conf import settings
from django.contrib.gis.geos import GEOSException, GEOSGeometry, Polygon
from django.db import DatabaseError
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.guards import audit, is_timeout, statement_timeout
from apps.api.models import Projects
from apps.api.permissions import MethodLevelPermission

from .exporter import NETWORKS, build_export


def _area(raw: str | None):
    """Polygon from EPSG:3857 GeoJSON, in the project SRID; None for the whole network."""
    if not raw:
        return None
    try:
        geom = GEOSGeometry(raw if raw.lstrip().startswith("{") else json.dumps(raw))
    except (GEOSException, ValueError, TypeError) as exc:
        raise ValueError("invalid polygon") from exc
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.empty:
        raise ValueError("polygon required")
    geom.srid = 3857
    geom.transform(int(settings.DEFAULT_SRID))
    if not geom.valid:
        geom = geom.buffer(0)
    return (
        geom if isinstance(geom, Polygon) or geom.geom_type == "MultiPolygon" else None
    )


EXPORT_TIMEOUT = 120


class NetworkExportView(APIView):
    """Download the Netzauskunft as ZIP.

    Query params (GET) or JSON body (POST):

    * ``project``: project id (required)
    * ``networks``: comma separated ``fiber,water,sewer,heat`` (default: all)
    * ``polygon``: GeoJSON polygon in EPSG:3857; omitted for the whole network
    * ``styles``: JSON with the user's map layouts (optional)
    """

    permission_classes = [IsAuthenticated, MethodLevelPermission]
    permission_model = "networkexport"
    # The export only reads; POST carries large polygons and style settings.
    required_levels = {"GET": "view", "POST": "view"}

    def get(self, request):
        """Build and return the ZIP."""
        return self._export(request.query_params)

    def post(self, request):
        """Same as GET with a JSON body (for large polygons)."""
        return self._export(request.data)

    def _export(self, params):
        project_id = str(params.get("project") or "")
        project = (
            Projects.objects.filter(pk=project_id).first()
            if project_id.isdigit()
            else None
        )
        if project is None:
            return Response(
                {"error": "project not found"}, status=status.HTTP_404_NOT_FOUND
            )
        raw_networks = params.get("networks") or ",".join(NETWORKS)
        if isinstance(raw_networks, str):
            raw_networks = raw_networks.split(",")
        networks = [n.strip() for n in raw_networks if n.strip() in NETWORKS]
        if not networks:
            return Response(
                {"error": "networks must be one or more of: " + ", ".join(NETWORKS)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            polygon = params.get("polygon")
            area = _area(json.dumps(polygon) if isinstance(polygon, dict) else polygon)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        styles = params.get("styles")
        if isinstance(styles, str):
            try:
                styles = json.loads(styles)
            except ValueError:
                styles = None
        try:
            with statement_timeout(EXPORT_TIMEOUT):
                data, filename, counts = build_export(project, networks, area, styles)
        except DatabaseError as exc:
            if not is_timeout(exc):
                raise
            return Response(
                {"error": "export took too long, choose a smaller area"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        audit(
            self.request,
            "Netzauskunft exportiert",
            project=project.pk,
            networks=",".join(networks),
            area="Polygon" if area is not None else "Komplettnetz",
            objects=sum(counts.values()),
        )
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
        response = HttpResponse(data, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response
