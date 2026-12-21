"""Data for the multi-line map display (Mehrstrichdarstellung).

The map normally draws one line per trench. In the multi-line display every
conduit in a trench gets its own line, drawn side by side with a fixed
on-screen spacing. This view returns one GeoJSON feature per trench/conduit
pair. The order of the lines, the links to the neighbouring trenches and the
snap targets of house connections come from :mod:`apps.api.multiline`; the
frontend turns them into screen offsets per zoom level.

The layout is computed for the whole project, so that the order of a bundle
does not depend on the map extent, and cached until the project's conduits,
trenches or microduct connections change.
"""

from __future__ import annotations

import json
import threading
from collections import OrderedDict

from django.db import connection
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .multiline import Connection, layout_lines
from .permissions import RoleBasedPermission

MAX_FEATURES = 10000
# Without a project (global view) the layout covers the bbox plus this margin.
GLOBAL_MARGIN = 500.0
CACHE_SIZE = 8

PAIRS_SQL = """
    SELECT
        t.uuid AS trench_uuid,
        t.id_trench,
        t.house_connection,
        c.uuid AS conduit_uuid,
        c.name AS conduit_name,
        c.color,
        sc.name_de AS sheath_color,
        sc.hex_code AS sheath_hex,
        sc.hex_code_secondary AS sheath_hex2,
        ct.conduit_type,
        st.status,
        nl.network_level,
        (SELECT COUNT(*) FROM public.microduct m WHERE m.uuid_conduit = c.uuid)
            AS microducts,
        ST_AsGeoJSON(t.geom_3857, 2) AS geometry
    FROM public.trench t
    JOIN public.trench_conduit_connect tcc ON tcc.uuid_trench = t.uuid
    JOIN public.conduit c ON c.uuid = tcc.uuid_conduit
    LEFT JOIN public.attributes_microduct_color sc ON sc.id = c.sheath_color
    LEFT JOIN public.attributes_conduit_type ct ON ct.id = c.conduit_type
    LEFT JOIN public.attributes_status st ON st.id = c.status
    LEFT JOIN public.attributes_network_level nl ON nl.id = c.network_level
    WHERE {where}
    ORDER BY t.uuid, c.name, c.uuid
"""

CONNECTIONS_SQL = """
    SELECT DISTINCT
        mf.uuid_conduit AS from_conduit,
        mc.uuid_trench_from AS from_trench,
        mt.uuid_conduit AS to_conduit,
        mc.uuid_trench_to AS to_trench,
        ST_X(n.geom_3857) AS x,
        ST_Y(n.geom_3857) AS y
    FROM public.microduct_connection mc
    JOIN public.microduct mf ON mf.uuid = mc.uuid_microduct_from
    JOIN public.microduct mt ON mt.uuid = mc.uuid_microduct_to
    JOIN public.node n ON n.uuid = mc.uuid_node
    JOIN public.trench t ON t.uuid = mc.uuid_trench_to
    WHERE mf.uuid_conduit <> mt.uuid_conduit AND {where}
"""

# Changes whenever anything the layout depends on changes.
SIGNATURE_SQL = """
    SELECT
        (SELECT COUNT(*) || ':' || COALESCE(SUM(hashtext(
            tcc.uuid::text || c.name || COALESCE(c.color, '')
            || COALESCE(c.sheath_color::text, '') || COALESCE(c.status::text, '')
            || c.conduit_type::text || COALESCE(c.network_level::text, '')
            || md5(ST_AsBinary(t.geom)))::bigint), 0)
         FROM public.trench t
         JOIN public.trench_conduit_connect tcc ON tcc.uuid_trench = t.uuid
         JOIN public.conduit c ON c.uuid = tcc.uuid_conduit
         WHERE t.project = %(project)s)
        || '|' ||
        (SELECT COUNT(*) || ':' || COALESCE(SUM(hashtext(mc.uuid::text)::bigint), 0)
         FROM public.microduct_connection mc
         JOIN public.trench t ON t.uuid = mc.uuid_trench_to
         WHERE t.project = %(project)s)
        || '|' ||
        (SELECT COALESCE(SUM(hashtext(id::text || hex_code
            || COALESCE(hex_code_secondary, ''))::bigint), 0)
         FROM public.attributes_microduct_color)
"""

_cache: OrderedDict[tuple, list[dict]] = OrderedDict()
_cache_lock = threading.Lock()


def _fetch(sql: str, params: dict) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _display_color(row: dict) -> str | None:
    """Sheath colour, else the map colour of the conduit."""
    return row["sheath_hex"] or row["color"] or None


def build_features(where: str, params: dict) -> list[dict]:
    """Compute the multi-line features for the trenches matching ``where``.

    Args:
        where: SQL condition on the trench alias ``t``.
        params: Query parameters for ``where``.

    Returns:
        GeoJSON features (EPSG:3857), each with a precomputed ``_bbox``.
    """
    pairs = _fetch(PAIRS_SQL.format(where=where), params)
    rows = []
    for pair in pairs:
        geometry = json.loads(pair["geometry"])
        if geometry.get("type") != "LineString":
            continue
        rows.append(
            {
                **pair,
                "trench": str(pair["trench_uuid"]),
                "conduit": str(pair["conduit_uuid"]),
                "coords": geometry["coordinates"],
                "name": pair["conduit_name"],
                "single": (pair["microducts"] or 0) <= 1,
                "color": _display_color(pair),
                "color2": pair["sheath_hex2"] if pair["sheath_hex"] else None,
                "map_color": pair["color"],
            }
        )
    connections = [
        Connection(
            from_conduit=str(row["from_conduit"]),
            from_trench=str(row["from_trench"]),
            to_conduit=str(row["to_conduit"]),
            to_trench=str(row["to_trench"]),
            point=(row["x"], row["y"]),
        )
        for row in _fetch(CONNECTIONS_SQL.format(where=where), params)
        if row["x"] is not None
    ]

    layout = layout_lines(rows, connections)
    names: dict[str, list[str]] = {}
    for line in layout.lines:
        names.setdefault(line.trench, [None] * line.slot_count)[line.slot] = str(
            line.props["name"]
        )

    features = []
    for line in layout.lines:
        props = line.props
        xs = [p[0] for p in line.coords]
        ys = [p[1] for p in line.coords]
        color = props["color"] or line.parent_color
        color2 = props["color2"] if props["color"] else line.parent_color2
        features.append(
            {
                "type": "Feature",
                "id": f"{line.trench}:{line.conduit}",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [list(p) for p in line.coords],
                },
                "properties": {
                    "kind": "conduit",
                    "trench_uuid": line.trench,
                    "id_trench": props["id_trench"],
                    "house_connection": props["house_connection"],
                    "conduit_uuid": line.conduit,
                    "conduit_name": props["name"],
                    "color": props["map_color"],
                    "sheath_color": props["sheath_color"],
                    "display_color": color,
                    "display_color2": color2,
                    "single": props["single"],
                    "conduit_type": props["conduit_type"],
                    "status": props["status"],
                    "network_level": props["network_level"],
                    "slot": line.slot,
                    "slot_count": line.slot_count,
                    "u": line.u,
                    "prev": line.prev,
                    "next": line.next,
                    "snap_start": line.snap_start,
                    "snap_end": line.snap_end,
                    "bundle_names": "\n".join(names[line.trench]),
                },
                "_bbox": (min(xs), min(ys), max(xs), max(ys)),
            }
        )
    for x, y in layout.branch_points:
        features.append(
            {
                "type": "Feature",
                "id": f"branch:{round(x, 1)}:{round(y, 1)}",
                "geometry": {"type": "Point", "coordinates": [x, y]},
                "properties": {"kind": "branch"},
                "_bbox": (x, y, x, y),
            }
        )
    return features


def project_features(project: int) -> list[dict]:
    """Cached :func:`build_features` for a whole project."""
    with connection.cursor() as cursor:
        cursor.execute(SIGNATURE_SQL, {"project": project})
        signature = cursor.fetchone()[0]
    key = (connection.settings_dict.get("NAME"), project, signature)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    features = build_features("t.project = %(project)s", {"project": project})
    with _cache_lock:
        for old in [k for k in _cache if k[:2] == key[:2]]:
            del _cache[old]
        _cache[key] = features
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return features


def _intersects(box: tuple, minx: float, miny: float, maxx: float, maxy: float):
    return box[0] <= maxx and box[2] >= minx and box[1] <= maxy and box[3] >= miny


class TrenchConduitLinesView(APIView):
    """GeoJSON of every conduit per trench inside a bounding box (EPSG:3857).

    Query parameters:
        bbox: ``minx,miny,maxx,maxy`` in EPSG:3857 (required).
        project: Project id; omit for all projects (global view).
    """

    permission_classes = [IsAuthenticated, RoleBasedPermission]
    permission_model = "conduit"

    def get(self, request):
        """Return a FeatureCollection with one line per trench/conduit pair."""
        try:
            minx, miny, maxx, maxy = (
                float(v) for v in request.query_params.get("bbox", "").split(",")
            )
        except ValueError:
            return Response(
                {"error": "bbox=minx,miny,maxx,maxy (EPSG:3857) is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        project = request.query_params.get("project")
        if project:
            try:
                features = project_features(int(project))
            except ValueError:
                return Response(
                    {"error": "project must be an integer"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            features = build_features(
                "t.geom_3857 && ST_MakeEnvelope("
                "%(minx)s, %(miny)s, %(maxx)s, %(maxy)s, 3857)",
                {
                    "minx": minx - GLOBAL_MARGIN,
                    "miny": miny - GLOBAL_MARGIN,
                    "maxx": maxx + GLOBAL_MARGIN,
                    "maxy": maxy + GLOBAL_MARGIN,
                },
            )

        selected = [
            {k: v for k, v in f.items() if k != "_bbox"}
            for f in features
            if _intersects(f["_bbox"], minx, miny, maxx, maxy)
        ]
        truncated = len(selected) > MAX_FEATURES
        return Response(
            {
                "type": "FeatureCollection",
                "features": selected[:MAX_FEATURES],
                "truncated": truncated,
            }
        )
