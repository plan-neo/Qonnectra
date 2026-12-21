"""API of the network analyses (mounted at ``/api/v1/analysis/``)."""

from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.http import HttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.guards import audit, is_timeout, statement_timeout
from apps.api.permissions import RoleBasedPermission

from . import heat, sewer, water

REGISTRY = {"sewer": sewer.ANALYSES, "heat": heat.ANALYSES, "water": water.ANALYSES}
RESERVED = {"project", "format"}
TIMEOUT = 90

# Allowed parameters per analysis: name -> (type, minimum, maximum).
_POINT = {"x": (float, -2.1e7, 2.1e7), "y": (float, -2.1e7, 2.1e7)}
_PERSONS = {"persons_per_unit": (float, 0.1, 10)}
_USE = {"litres_per_day": (float, 10, 1000)}
PARAMS = {
    ("sewer", "slope"): {"fixed_min": (float, 0, 200)},
    ("sewer", "profile"): {**_POINT},
    ("sewer", "catchment"): {**_PERSONS, **_POINT},
    ("sewer", "inspection"): {"max_age_years": (float, 1, 50)},
    ("sewer", "rehab"): {
        "budget": (float, 1000, 1e9),
        "start_year": (float, 2000, 2100),
    },
    ("heat", "densification"): {
        "distance": (float, 1, 200),
        "kw_per_unit": (float, 0.5, 100),
    },
    ("heat", "density"): {
        "cell": (float, 25, 500),
        "full_load_hours": (float, 100, 8760),
        "kw_per_unit": (float, 0.5, 100),
        "include_potential": (bool, None, None),
    },
    ("heat", "losses"): {
        "ground_temperature": (float, -10, 30),
        "full_load_hours": (float, 100, 8760),
    },
    ("heat", "hydraulics"): {
        "delta_t": (float, 5, 80),
        "simultaneity": (float, 0.1, 1),
        "roughness_mm": (float, 0.001, 5),
        "max_r": (float, 10, 2000),
        "max_v": (float, 0.1, 10),
        "station_dp_bar": (float, 0, 10),
    },
    ("water", "fire"): {"radius": (float, 10, 1000), "demand": (float, 6, 400)},
    ("water", "stagnation"): {**_PERSONS, **_USE, "warn_hours": (float, 1, 720)},
    ("water", "breaks"): {"match_distance": (float, 1, 100)},
    ("water", "valves"): {
        "valve_years": (float, 0.25, 20),
        "hydrant_years": (float, 0.25, 20),
        "include_house": (bool, None, None),
    },
    ("water", "hydraulics"): {
        "source_head": (float, 1, 200),
        "peak_factor": (float, 1, 10),
        **_PERSONS,
        **_USE,
        "min_pressure_bar": (float, 0, 10),
    },
    ("water", "epanet"): {"source_head": (float, 1, 200), **_PERSONS, **_USE},
}


class ParamError(ValueError):
    """An analysis parameter that is unknown, of the wrong type or out of range."""


def parse_params(utility: str, name: str, query) -> dict:
    """Validated parameters of an analysis from the query string."""
    allowed = PARAMS.get((utility, name), {})
    params = {}
    for key, raw in query.items():
        if key in RESERVED or raw == "":
            continue
        if key not in allowed:
            raise ParamError(f"unknown parameter '{key}'")
        kind, low, high = allowed[key]
        text = str(raw).strip()
        if kind is bool:
            if text.lower() not in ("true", "false", "1", "0"):
                raise ParamError(f"'{key}' must be true or false")
            params[key] = text.lower() in ("true", "1")
            continue
        try:
            value = float(text.replace(",", "."))
        except ValueError as exc:
            raise ParamError(f"'{key}' must be a number") from exc
        if not (low <= value <= high):
            raise ParamError(f"'{key}' must be between {low:g} and {high:g}")
        params[key] = value
    return params


def _bad(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _project(request):
    try:
        return int(request.query_params.get("project") or request.data.get("project"))
    except (TypeError, ValueError):
        return None


class AnalysisView(APIView):
    """Run an analysis: ``GET /analysis/<utility>/<name>/?project=..&param=..``."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "networkanalysis"

    def get(self, request, utility, name):
        analyses = REGISTRY.get(utility, {})
        func = analyses.get(name)
        if func is None:
            return Response(
                {"error": "unknown analysis"}, status=status.HTTP_404_NOT_FOUND
            )
        project = _project(request)
        if project is None:
            return Response(
                {"error": "project is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            params = parse_params(utility, name, request.query_params)
        except ParamError as exc:
            return _bad(str(exc))
        try:
            with statement_timeout(TIMEOUT):
                return Response(func(project, **params))
        except DatabaseError as exc:
            if not is_timeout(exc):
                raise
            return _bad("analysis took too long", status.HTTP_503_SERVICE_UNAVAILABLE)


class InspectionImportView(APIView):
    """Upload CCTV findings as CSV (Haltung;Station;Code;Klasse;Datum;Bemerkung)."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "sewerdamage"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        project = _project(request)
        upload = request.FILES.get("file")
        if project is None or upload is None:
            return Response(
                {"error": "project and file are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if upload.size > 5 * 1024 * 1024:
            return Response(
                {"error": "file too large"}, status=status.HTTP_400_BAD_REQUEST
            )
        report = sewer.import_inspection(project, upload.read())
        audit(
            request,
            "TV-Befunde importiert",
            project=project,
            created=report["created"],
            pipes=report["pipes"],
            errors=len(report["errors"]),
        )
        return Response(report)


class EpanetExportView(APIView):
    """The water network as EPANET .inp file."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "networkexport"

    def get(self, request):
        project = _project(request)
        if project is None:
            return Response(
                {"error": "project is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            params = parse_params("water", "epanet", request.query_params)
        except ParamError as exc:
            return _bad(str(exc))
        with statement_timeout(TIMEOUT):
            text = water.epanet_inp(project, **params)
        audit(request, "EPANET-Export", project=project)
        response = HttpResponse(text, content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="wassernetz_{project}.inp"'
        )
        return response


class ValveOperatedView(APIView):
    """Mark a fitting as operated today."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "waterfitting"
    parser_classes = [JSONParser]

    def post(self, request):
        project = _project(request)
        uuid = request.data.get("uuid")
        if project is None or not uuid:
            return Response(
                {"error": "project and uuid are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            found = water.mark_operated(project, str(uuid))
        except (ValueError, ValidationError, DatabaseError):
            found = False
        if not found:
            return Response({"error": "not found"}, status=status.HTTP_404_NOT_FOUND)
        audit(request, "Armatur als betätigt markiert", project=project, uuid=str(uuid))
        return Response({"ok": True})
