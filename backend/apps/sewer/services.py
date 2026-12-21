"""Topology helpers and the flow path analysis of the sewer network."""

from __future__ import annotations

import json
from collections import defaultdict, deque

from django.contrib.gis.geos import GEOSGeometry, MultiLineString, Point
from django.db import transaction

from apps.api.models import ResidentialUnit
from apps.water.serializers import _to_3857
from apps.water.services import _split_line

from .models import (
    SewerManhole,
    SewerPipe,
    SewerServiceConnection,
    SewerStructure,
)

SNAP_TOLERANCE = 0.5
"""Metres within which points count as the same network node."""
CONNECTION_TOLERANCE = 1.0
"""Metres within which a house connection counts as joining a sewer."""


def node_key(x: float, y: float) -> tuple[int, int]:
    """Grid key of a network node; points closer than the tolerance share a key."""
    return (round(x / SNAP_TOLERANCE), round(y / SNAP_TOLERANCE))


def _geojson_3857(geom: GEOSGeometry) -> dict:
    """GeoJSON dict of a geometry in EPSG:3857."""
    return json.loads(geom.transform(_to_3857(geom.srid), clone=True).geojson)


def _pipe_copy_fields(pipe: SewerPipe) -> dict:
    """Attributes a split-off sewer part inherits."""
    return {
        "name": pipe.name,
        "system": pipe.system,
        "pipe_type": pipe.pipe_type,
        "material_id": pipe.material_id,
        "diameter_dn": pipe.diameter_dn,
        "condition_class": pipe.condition_class,
        "inspection_date": pipe.inspection_date,
        "status_id": pipe.status_id,
        "year": pipe.year,
        "comment": pipe.comment,
        "project_id": pipe.project_id,
        "flag_id": pipe.flag_id,
    }


def manhole_at(point: Point, project_id: int) -> SewerManhole | None:
    """The manhole within the snap tolerance of ``point``, if any."""
    return (
        SewerManhole.objects.filter(
            project_id=project_id, geom__dwithin=(point, SNAP_TOLERANCE)
        )
        .order_by("uuid")
        .first()
    )


def link_manholes(pipe: SewerPipe) -> None:
    """Set the upstream and downstream manholes from the sewer's end points."""
    srid = pipe.geom.srid
    up = manhole_at(Point(*pipe.geom.coords[0], srid=srid), pipe.project_id)
    down = manhole_at(Point(*pipe.geom.coords[-1], srid=srid), pipe.project_id)
    changed = []
    if up and pipe.manhole_upstream_id != up.uuid:
        pipe.manhole_upstream = up
        changed.append("manhole_upstream")
        if pipe.invert_start is None and up.invert_level is not None:
            pipe.invert_start = up.invert_level
            changed.append("invert_start")
    if down and pipe.manhole_downstream_id != down.uuid:
        pipe.manhole_downstream = down
        changed.append("manhole_downstream")
        if pipe.invert_end is None and down.invert_level is not None:
            pipe.invert_end = down.invert_level
            changed.append("invert_end")
    if changed:
        pipe.save()


@transaction.atomic
def split_pipe_at(point: Point, project_id: int, exclude=None) -> Point:
    """Split every sewer that ``point`` lies on (not at its ends).

    A manhole placed on a sewer divides it into two sewers (Haltungen); the
    invert level at the split is interpolated.

    Returns:
        Point: ``point`` snapped onto the sewer, else unchanged.
    """
    snapped = point
    candidates = SewerPipe.objects.filter(
        project_id=project_id, geom__dwithin=(point, SNAP_TOLERANCE)
    )
    if exclude:
        candidates = candidates.exclude(uuid__in=exclude)
    for pipe in candidates:
        line = pipe.geom
        start, end = Point(line.coords[0]), Point(line.coords[-1])
        if (
            point.distance(start) <= SNAP_TOLERANCE
            or point.distance(end) <= SNAP_TOLERANCE
        ):
            snapped = (
                Point(*line.coords[0], srid=line.srid)
                if point.distance(start) <= point.distance(end)
                else Point(*line.coords[-1], srid=line.srid)
            )
            continue
        first, second, snapped = _split_line(line, point)
        mid_invert = None
        if pipe.invert_start is not None and pipe.invert_end is not None:
            share = first.length / line.length
            mid_invert = round(
                pipe.invert_start + (pipe.invert_end - pipe.invert_start) * share, 2
            )
        invert_end, downstream = pipe.invert_end, pipe.manhole_downstream
        pipe.geom = first
        pipe.invert_end = mid_invert
        pipe.manhole_downstream = None
        pipe.save()
        SewerPipe.objects.create(
            geom=second,
            invert_start=mid_invert,
            invert_end=invert_end,
            manhole_downstream=downstream,
            **_pipe_copy_fields(pipe),
        )
    return snapped


def connect_pipe_ends(pipe: SewerPipe) -> None:
    """Split sewers the new sewer's ends touch and link the manholes at its ends."""
    for coord in (pipe.geom.coords[0], pipe.geom.coords[-1]):
        split_pipe_at(
            Point(*coord, srid=pipe.geom.srid), pipe.project_id, exclude=[pipe.uuid]
        )
    link_manholes(pipe)


def link_pipes_to_manhole(manhole: SewerManhole) -> None:
    """Link the sewers that start or end at a (new or moved) manhole."""
    for pipe in SewerPipe.objects.filter(
        project_id=manhole.project_id, geom__dwithin=(manhole.geom, SNAP_TOLERANCE)
    ):
        link_manholes(pipe)


def _address_label(conn) -> str | None:
    a = conn.address
    if a is None:
        return None
    return f"{a.street} {a.housenumber}{a.house_number_suffix or ''}"


def flow_trace(
    project_id: int,
    direction: str,
    *,
    pipe: SewerPipe | None = None,
    manhole: SewerManhole | None = None,
) -> dict:
    """Follow the flow from a sewer or manhole downstream or upstream.

    Downstream gives the path the water takes to the treatment plant or an
    outfall, e.g. to find where a spill ends up. Upstream gives the catchment:
    every sewer and house connection that drains through the start point,
    e.g. who is affected by a blockage or whose water reaches a damage.

    Args:
        project_id: Project of the network.
        direction: ``"down"`` or ``"up"``.
        pipe: Start sewer (included in the result), or
        manhole: start manhole.

    Returns:
        dict: ``pipes``, ``manholes``, ``structures``, ``connections`` and ``totals``.
    """
    pipes = list(
        SewerPipe.objects.filter(project_id=project_id).only(
            "uuid", "geom", "name", "diameter_dn", "system"
        )
    )
    out_of: dict[tuple[int, int], list] = defaultdict(list)
    into: dict[tuple[int, int], list] = defaultdict(list)
    ends = {}
    for p in pipes:
        a = node_key(*p.geom.coords[0])
        b = node_key(*p.geom.coords[-1])
        ends[p.uuid] = (a, b)
        out_of[a].append(p)
        into[b].append(p)

    down = direction == "down"
    visited: dict = {}
    if pipe is not None:
        visited[pipe.uuid] = pipe
        start_node = ends.get(pipe.uuid, (None, None))[1 if down else 0]
    else:
        start_node = node_key(manhole.geom.x, manhole.geom.y)
    queue = deque([start_node])
    nodes = {start_node}
    while queue:
        node = queue.popleft()
        for p in (out_of if down else into).get(node, ()):
            if p.uuid in visited:
                continue
            visited[p.uuid] = p
            nxt = ends[p.uuid][1 if down else 0]
            if nxt not in nodes:
                nodes.add(nxt)
                queue.append(nxt)
    if pipe is not None:
        nodes |= set(ends.get(pipe.uuid, ()))

    traced = list(visited.values())
    manholes = [
        m
        for m in SewerManhole.objects.filter(project_id=project_id)
        if node_key(m.geom.x, m.geom.y) in nodes
    ]
    structures = [
        s
        for s in SewerStructure.objects.filter(project_id=project_id).select_related(
            "structure_type"
        )
        if node_key(s.geom.x, s.geom.y) in nodes
    ]
    connections = []
    if traced:
        multi = MultiLineString([p.geom for p in traced], srid=traced[0].geom.srid)
        candidates = SewerServiceConnection.objects.filter(
            project_id=project_id, geom__dwithin=(multi, CONNECTION_TOLERANCE)
        ).select_related("address")
        connections = [
            c
            for c in candidates
            if Point(*c.geom.coords[-1], srid=c.geom.srid).distance(multi)
            <= CONNECTION_TOLERANCE
        ]
    address_ids = {c.address_id for c in connections if c.address_id}
    units = ResidentialUnit.objects.filter(uuid_address__in=address_ids).count()

    connections.sort(
        key=lambda c: (c.address.street, c.address.housenumber)
        if c.address
        else ("", 0)
    )
    return {
        "direction": "down" if down else "up",
        "pipes": [
            {"uuid": str(p.uuid), "geometry": _geojson_3857(p.geom)} for p in traced
        ],
        "manholes": [
            {"uuid": str(m.uuid), "name": m.name, "geometry": _geojson_3857(m.geom)}
            for m in manholes
        ],
        "structures": [
            {
                "uuid": str(s.uuid),
                "name": s.name,
                "structure_type": s.structure_type.structure_type,
                "is_outlet": s.structure_type.is_outlet,
                "geometry": _geojson_3857(s.geom),
            }
            for s in structures
        ],
        "connections": [
            {
                "uuid": str(c.uuid),
                "name": c.name,
                "address": _address_label(c),
                "geometry": _geojson_3857(c.geom),
            }
            for c in connections
        ],
        "totals": {
            "pipes": len(traced),
            "length": round(sum(p.geom.length for p in traced), 1),
            "manholes": len(manholes),
            "structures": len(structures),
            "connections": len(connections),
            "addresses": len(address_ids),
            "residential_units": units,
        },
    }
