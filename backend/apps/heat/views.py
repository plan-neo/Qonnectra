"""REST API of the heating network."""

import uuid

from django.contrib.gis.db.models import Extent
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Polygon
from django.db import transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.models import Address
from apps.api.pageination import CustomPagination
from apps.api.permissions import RoleBasedPermission
from apps.water.geojson import feature_collection

from .models import (
    HeatFitting,
    HeatPipe,
    HeatStructure,
    HeatSubstation,
)
from .serializers import (
    HeatFittingSerializer,
    HeatPipeSerializer,
    HeatStructureSerializer,
    HeatSubstationSerializer,
    LookupSerializer,
)
from .services import (
    connect_pipe_ends,
    load_balance,
    shutoff_simulation,
    split_pipe_at,
)

MAX_MAP_FEATURES = 20000
# Properties the map styles and labels need, per kind (property -> ORM lookup).
_COMMON_MAP_FIELDS = {"name": "name", "status_name": "status__status"}
MAP_FIELDS = {
    "pipe": {
        **_COMMON_MAP_FIELDS,
        "level": "level",
        "medium": "medium",
        "diameter_dn": "diameter_dn",
        "pipe_system_name": "pipe_system__pipe_system",
    },
    "fitting": {
        **_COMMON_MAP_FIELDS,
        "fitting_type_name": "fitting_type__fitting_type",
        "is_valve": "fitting_type__is_valve",
        "normally_open": "normally_open",
        "diameter_dn": "diameter_dn",
    },
    "structure": {
        **_COMMON_MAP_FIELDS,
        "structure_type_name": "structure_type__structure_type",
        "is_source": "structure_type__is_source",
        "capacity_kw": "capacity_kw",
    },
    "substation": {
        **_COMMON_MAP_FIELDS,
        "meter_number": "meter_number",
        "connected_load_kw": "connected_load_kw",
    },
}
ADDRESS_RADIUS = 30  # m: a new service connection links the nearest address within


def bbox_filter(queryset, bbox: str | None):
    """Restrict to features intersecting ``minx,miny,maxx,maxy`` (EPSG:3857)."""
    if not bbox:
        return queryset
    try:
        minx, miny, maxx, maxy = (float(v) for v in bbox.split(","))
    except ValueError:
        return queryset.none()
    envelope = Polygon.from_bbox((minx, miny, maxx, maxy))
    envelope.srid = 3857
    return queryset.filter(geom_3857__intersects=envelope)


class HeatViewSetBase(viewsets.ModelViewSet):
    """CRUD with project, search and bbox filters.

    Query params: ``project``, ``search``, ``bbox`` (EPSG:3857),
    ``no_pagination=true`` for the full list.
    """

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    pagination_class = CustomPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "pk"
    search_fields: tuple[str, ...] = ("name",)
    select: tuple[str, ...] = ("status",)

    def get_queryset(self):
        """Apply the list filters."""
        qs = self.queryset.select_related(*self.select)
        params = self.request.query_params
        if params.get("project"):
            qs = qs.filter(project_id=params["project"])
        search = (params.get("search") or "").strip()
        if search:
            q = Q()
            for f in self.search_fields:
                q |= Q(**{f"{f}__icontains": search})
            qs = qs.filter(q)
        return bbox_filter(qs, params.get("bbox"))

    def paginate_queryset(self, queryset):
        """Skip pagination with ``no_pagination=true``."""
        if self.request.query_params.get("no_pagination") == "true":
            return None
        return super().paginate_queryset(queryset)


class HeatPipeViewSet(HeatViewSetBase):
    """Heating pipes. New and moved end points split the pipes they touch."""

    queryset = HeatPipe.objects.all()
    serializer_class = HeatPipeSerializer
    search_fields = ("name", "pipe_system__pipe_system")
    select = ("status", "pipe_system")

    @transaction.atomic
    def perform_create(self, serializer):
        """Create, then form T-junctions at the end points."""
        connect_pipe_ends(serializer.save())

    @transaction.atomic
    def perform_update(self, serializer):
        """Update, then form T-junctions at moved end points."""
        pipe = serializer.save()
        if "geom" in serializer.validated_data:
            connect_pipe_ends(pipe)


class HeatFittingViewSet(HeatViewSetBase):
    """Fittings. A fitting placed on a pipe splits it and snaps onto it."""

    queryset = HeatFitting.objects.all()
    serializer_class = HeatFittingSerializer
    search_fields = ("name", "fitting_type__fitting_type")
    select = ("status", "fitting_type")

    def _snap(self, serializer):
        data = serializer.validated_data
        if "geom" in data:
            project_id = data.get(
                "project", getattr(serializer.instance, "project", None)
            )
            project_id = getattr(project_id, "pk", project_id)
            data["geom"] = split_pipe_at(data["geom"], project_id)

    @transaction.atomic
    def perform_create(self, serializer):
        """Split the pipe under the fitting, then create it."""
        self._snap(serializer)
        serializer.save()

    @transaction.atomic
    def perform_update(self, serializer):
        """Split the pipe under a moved fitting."""
        self._snap(serializer)
        serializer.save()


class HeatStructureViewSet(HeatViewSetBase):
    """Structures."""

    queryset = HeatStructure.objects.all()
    serializer_class = HeatStructureSerializer
    search_fields = ("name", "structure_type__structure_type")
    select = ("status", "structure_type")


class HeatSubstationViewSet(HeatViewSetBase):
    """Substations. Without an address, the nearest one (30 m) is linked."""

    queryset = HeatSubstation.objects.all()
    serializer_class = HeatSubstationSerializer
    search_fields = ("name", "meter_number", "address__street")
    select = ("status", "address")

    def perform_create(self, serializer):
        """Link the nearest address of the project when none was given."""
        data = serializer.validated_data
        if not data.get("address") and data.get("geom") is not None:
            nearest = (
                Address.objects.filter(
                    project=data["project"],
                    geom__dwithin=(data["geom"], ADDRESS_RADIUS),
                )
                .annotate(distance=Distance("geom", data["geom"]))
                .order_by("distance")
                .first()
            )
            if nearest is not None:
                data["address"] = nearest
        serializer.save()


KINDS = {
    "pipe": HeatPipeViewSet,
    "fitting": HeatFittingViewSet,
    "structure": HeatStructureViewSet,
    "substation": HeatSubstationViewSet,
}


class HeatMapView(APIView):
    """GeoJSON FeatureCollection (EPSG:3857) of one feature kind for the map.

    Query params: ``kind`` (pipe, fitting, structure, substation), ``bbox``,
    ``project``.
    """

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "heatpipe"

    def get(self, request):
        """Return the features of one kind in the bounding box."""
        viewset = KINDS.get(request.query_params.get("kind", ""))
        if viewset is None:
            return Response(
                {"error": "kind must be one of: " + ", ".join(KINDS)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        kind = request.query_params["kind"]
        qs = viewset.queryset
        if request.query_params.get("project"):
            qs = qs.filter(project_id=request.query_params["project"])
        qs = bbox_filter(qs, request.query_params.get("bbox"))[:MAX_MAP_FEATURES]
        return feature_collection(qs, MAP_FIELDS[kind], kind)


class HeatExtentView(APIView):
    """Bounding box (EPSG:3857) of a project's heating network, for the first view."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "heatpipe"

    def get(self, request):
        """Return ``[minx, miny, maxx, maxy]`` or ``null`` without features."""
        project = request.query_params.get("project")
        if not project:
            return Response(
                {"error": "project is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        extents = []
        for viewset in KINDS.values():
            box = viewset.queryset.filter(project_id=project).aggregate(
                e=Extent("geom_3857")
            )["e"]
            if box:
                extents.append(box)
        if not extents:
            return Response({"extent": None})
        return Response(
            {
                "extent": [
                    min(e[0] for e in extents),
                    min(e[1] for e in extents),
                    max(e[2] for e in extents),
                    max(e[3] for e in extents),
                ]
            }
        )


class HeatLookupView(APIView):
    """Choice lists for the heat forms."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "heatpipe"

    def get(self, request):
        """Return materials, fitting and structure types, pipe functions."""
        return Response(LookupSerializer({}).data)


class HeatShutoffView(APIView):
    """Shut-off simulation for a damaged pipe (``?pipe=<uuid>``)."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "heatpipe"

    def get(self, request):
        """Return the valves to close and what loses its supply."""
        try:
            pipe_id = uuid.UUID(str(request.query_params.get("pipe")))
        except ValueError:
            pipe_id = None
        pipe = HeatPipe.objects.filter(uuid=pipe_id).first() if pipe_id else None
        if pipe is None:
            return Response(
                {"error": "Pipe not found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(shutoff_simulation(pipe))


class HeatLoadView(APIView):
    """Load balance: connected load carried by every pipe (``?project=<id>``)."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "heatpipe"

    def get(self, request):
        """Return the load per pipe, per source and the totals."""
        project = request.query_params.get("project")
        if not project or not str(project).isdigit():
            return Response(
                {"error": "project is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(load_balance(int(project)))
