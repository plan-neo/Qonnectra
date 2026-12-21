"""REST API of the sewer network."""

import uuid

from django.contrib.gis.db.models import Extent
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.models import Address
from apps.api.permissions import RoleBasedPermission
from apps.water.geojson import feature_collection
from apps.water.views import MAX_MAP_FEATURES, WaterViewSetBase, bbox_filter

from .models import (
    SewerDamage,
    SewerManhole,
    SewerPipe,
    SewerServiceConnection,
    SewerStructure,
)
from .serializers import (
    LookupSerializer,
    SewerDamageSerializer,
    SewerManholeSerializer,
    SewerPipeSerializer,
    SewerServiceConnectionSerializer,
    SewerStructureSerializer,
)
from .services import (
    connect_pipe_ends,
    flow_trace,
    link_pipes_to_manhole,
    split_pipe_at,
)

ADDRESS_RADIUS = 30  # m: a new house connection links the nearest address within
DAMAGE_RADIUS = 3  # m: a new damage is placed on the nearest sewer within


def _project_id(serializer):
    project = serializer.validated_data.get(
        "project", getattr(serializer.instance, "project", None)
    )
    return getattr(project, "pk", project)


class SewerViewSetBase(WaterViewSetBase):
    """CRUD with project, search and bbox filters (same behaviour as the water API)."""


class SewerPipeViewSet(SewerViewSetBase):
    """Sewers. Their ends split sewers they touch and link the manholes there."""

    queryset = SewerPipe.objects.all()
    serializer_class = SewerPipeSerializer
    search_fields = ("name", "material__material")
    select = ("status", "material", "manhole_upstream", "manhole_downstream")

    @transaction.atomic
    def perform_create(self, serializer):
        """Create, then connect the ends."""
        connect_pipe_ends(serializer.save())

    @transaction.atomic
    def perform_update(self, serializer):
        """Update, then connect moved ends."""
        pipe = serializer.save()
        if "geom" in serializer.validated_data:
            pipe.manhole_upstream = pipe.manhole_downstream = None
            pipe.save()
            connect_pipe_ends(pipe)


class SewerManholeViewSet(SewerViewSetBase):
    """Manholes. A manhole placed on a sewer splits it and snaps onto it."""

    queryset = SewerManhole.objects.all()
    serializer_class = SewerManholeSerializer
    search_fields = ("name",)
    select = ("status", "material")

    def _place(self, serializer):
        data = serializer.validated_data
        if "geom" in data:
            data["geom"] = split_pipe_at(data["geom"], _project_id(serializer))
        manhole = serializer.save()
        if "geom" in data:
            link_pipes_to_manhole(manhole)

    @transaction.atomic
    def perform_create(self, serializer):
        """Split the sewer under the manhole, create it and link the sewers."""
        self._place(serializer)

    @transaction.atomic
    def perform_update(self, serializer):
        """Same for a moved manhole."""
        self._place(serializer)


class SewerServiceConnectionViewSet(SewerViewSetBase):
    """House connections, drawn from the building to the sewer.

    Without an address, the nearest one (30 m from the building end) is linked.
    """

    queryset = SewerServiceConnection.objects.all()
    serializer_class = SewerServiceConnectionSerializer
    search_fields = ("name", "address__street")
    select = ("status", "material", "address")

    def perform_create(self, serializer):
        """Link the nearest address of the project when none was given."""
        data = serializer.validated_data
        geom = data.get("geom")
        if not data.get("address") and geom is not None:
            start = Point(*geom.coords[0], srid=geom.srid)
            nearest = (
                Address.objects.filter(
                    project=data["project"], geom__dwithin=(start, ADDRESS_RADIUS)
                )
                .annotate(distance=Distance("geom", start))
                .order_by("distance")
                .first()
            )
            if nearest is not None:
                data["address"] = nearest
        serializer.save()


class SewerStructureViewSet(SewerViewSetBase):
    """Special structures."""

    queryset = SewerStructure.objects.all()
    serializer_class = SewerStructureSerializer
    search_fields = ("name", "structure_type__structure_type")
    select = ("status", "structure_type")


class SewerDamageViewSet(SewerViewSetBase):
    """Damages. A new damage snaps onto the nearest sewer and gets its position."""

    queryset = SewerDamage.objects.all()
    serializer_class = SewerDamageSerializer
    search_fields = ("name", "code", "pipe__name")
    select = ("status", "pipe")

    def _locate(self, serializer):
        data = serializer.validated_data
        geom = data.get("geom")
        if geom is None:
            return
        pipe = (
            SewerPipe.objects.filter(
                project_id=_project_id(serializer),
                geom__dwithin=(geom, DAMAGE_RADIUS),
            )
            .annotate(distance=Distance("geom", geom))
            .order_by("distance")
            .first()
        )
        if pipe is not None:
            position = pipe.geom.project(geom)
            snapped = pipe.geom.interpolate(position)
            data["geom"] = Point(snapped.x, snapped.y, srid=geom.srid)
            data["pipe"] = pipe
            data["position"] = round(position, 1)

    @transaction.atomic
    def perform_create(self, serializer):
        """Place the damage on its sewer."""
        self._locate(serializer)
        serializer.save()

    @transaction.atomic
    def perform_update(self, serializer):
        """Re-place a moved damage."""
        self._locate(serializer)
        serializer.save()


KINDS = {
    "pipe": SewerPipeViewSet,
    "manhole": SewerManholeViewSet,
    "connection": SewerServiceConnectionViewSet,
    "structure": SewerStructureViewSet,
    "damage": SewerDamageViewSet,
}

# Properties the map styles and labels need, per kind (property -> ORM lookup).
_COMMON_MAP_FIELDS = {"name": "name", "status_name": "status__status"}
MAP_FIELDS = {
    "pipe": {
        **_COMMON_MAP_FIELDS,
        "system": "system",
        "pipe_type": "pipe_type",
        "diameter_dn": "diameter_dn",
        "material_name": "material__material",
        "slope": "slope",
        "condition_class": "condition_class",
    },
    "manhole": {
        **_COMMON_MAP_FIELDS,
        "system": "system",
        "cover_level": "cover_level",
        "invert_level": "invert_level",
    },
    "connection": {
        **_COMMON_MAP_FIELDS,
        "system": "system",
        "diameter_dn": "diameter_dn",
    },
    "structure": {
        **_COMMON_MAP_FIELDS,
        "structure_type_name": "structure_type__structure_type",
        "is_outlet": "structure_type__is_outlet",
    },
    "damage": {
        **_COMMON_MAP_FIELDS,
        "code": "code",
        "condition_class": "condition_class",
    },
}


class SewerMapView(APIView):
    """GeoJSON FeatureCollection (EPSG:3857) of one feature kind for the map.

    Query params: ``kind`` (pipe, manhole, connection, structure, damage),
    ``bbox``, ``project``.
    """

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "sewerpipe"

    def get(self, request):
        """Return the features of one kind in the bounding box."""
        kind = request.query_params.get("kind", "")
        viewset = KINDS.get(kind)
        if viewset is None:
            return Response(
                {"error": "kind must be one of: " + ", ".join(KINDS)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = viewset.queryset
        if request.query_params.get("project"):
            qs = qs.filter(project_id=request.query_params["project"])
        qs = bbox_filter(qs, request.query_params.get("bbox"))[:MAX_MAP_FEATURES]
        return feature_collection(qs, MAP_FIELDS[kind], kind)


class SewerExtentView(APIView):
    """Bounding box (EPSG:3857) of a project's sewer network, for the first view."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "sewerpipe"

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


class SewerLookupView(APIView):
    """Choice lists for the sewer forms."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "sewerpipe"

    def get(self, request):
        """Return materials, structure types, systems, sewer types and damage codes."""
        return Response(LookupSerializer({}).data)


class SewerFlowView(APIView):
    """Flow path analysis: ``?pipe=<uuid>`` or ``?manhole=<uuid>``, ``direction=down|up``."""

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "sewerpipe"

    def get(self, request):
        """Return the sewers, manholes, structures and connections on the flow path."""
        direction = request.query_params.get("direction", "down")
        if direction not in ("down", "up"):
            return Response(
                {"error": "direction must be down or up"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        def find(model, param):
            try:
                key = uuid.UUID(str(request.query_params.get(param)))
            except ValueError:
                return None
            return model.objects.filter(uuid=key).first()

        pipe = find(SewerPipe, "pipe") if "pipe" in request.query_params else None
        manhole = (
            find(SewerManhole, "manhole") if "manhole" in request.query_params else None
        )
        start = pipe or manhole
        if start is None:
            return Response(
                {"error": "Start not found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(
            flow_trace(start.project_id, direction, pipe=pipe, manhole=manhole)
        )
