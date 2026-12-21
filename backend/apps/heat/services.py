"""Topology helpers and the shut-off simulation of the heating network."""

from __future__ import annotations

from collections import defaultdict, deque

from django.contrib.gis.geos import GEOSGeometry, LineString, MultiLineString, Point
from django.db import transaction

from apps.api.models import ResidentialUnit

from .models import HeatFitting, HeatPipe, HeatStructure, HeatSubstation

SNAP_TOLERANCE = 0.5
"""Metres within which points count as the same network node."""
CONNECTION_TOLERANCE = 1.0
"""Metres within which a substation counts as attached to a pipe."""


def node_key(x: float, y: float) -> tuple[int, int]:
    """Grid key of a network node; points closer than the tolerance share a key."""
    return (round(x / SNAP_TOLERANCE), round(y / SNAP_TOLERANCE))


def _pipe_copy_fields(pipe: HeatPipe) -> dict:
    """Attributes a split-off pipe part inherits."""
    return {
        "name": pipe.name,
        "level": pipe.level,
        "medium": pipe.medium,
        "pipe_system_id": pipe.pipe_system_id,
        "diameter_dn": pipe.diameter_dn,
        "insulation_series": pipe.insulation_series,
        "supply_temperature": pipe.supply_temperature,
        "return_temperature": pipe.return_temperature,
        "pressure_stage": pipe.pressure_stage,
        "status_id": pipe.status_id,
        "year": pipe.year,
        "comment": pipe.comment,
        "project_id": pipe.project_id,
        "flag_id": pipe.flag_id,
    }


def _split_line(line: LineString, point: Point) -> tuple[LineString, LineString, Point]:
    """Split ``line`` at the location closest to ``point``.

    Returns:
        tuple: First part, second part and the split point on the line.
    """
    distance = line.project(point)
    split = line.interpolate(distance)
    coords = list(line.coords)
    walked = 0.0
    first = [coords[0]]
    for i in range(1, len(coords)):
        x0, y0 = coords[i - 1]
        x1, y1 = coords[i]
        segment = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        if walked + segment >= distance:
            first.append((split.x, split.y))
            second = [(split.x, split.y)] + coords[i:]
            break
        first.append((x1, y1))
        walked += segment
    else:  # pragma: no cover - distance never exceeds the line length
        second = [(split.x, split.y), coords[-1]]
    return (
        LineString(first, srid=line.srid),
        LineString(second, srid=line.srid),
        Point(split.x, split.y, srid=line.srid),
    )


@transaction.atomic
def split_pipe_at(point: Point, project_id: int, exclude=None) -> Point:
    """Split every pipe of a project that ``point`` lies on (not at its ends).

    Fittings and T-junctions need a pipe end point to be part of the network
    topology, so the pipe is cut in two there.

    Args:
        point: Location in the project SRID.
        project_id: Project whose pipes are split.
        exclude: Pipe UUIDs to leave alone, e.g. the pipe just drawn.

    Returns:
        Point: ``point`` snapped onto the first pipe it split, else unchanged.
    """
    snapped = point
    candidates = HeatPipe.objects.filter(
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
            # Already a node: snap onto the end point.
            snapped = (
                Point(*line.coords[0], srid=line.srid)
                if point.distance(start) <= point.distance(end)
                else Point(*line.coords[-1], srid=line.srid)
            )
            continue
        first, second, snapped = _split_line(line, point)
        pipe.geom = first
        pipe.save()
        HeatPipe.objects.create(geom=second, **_pipe_copy_fields(pipe))
    return snapped


def connect_pipe_ends(pipe: HeatPipe) -> None:
    """Split pipes that the new pipe's end points touch, forming T-junctions."""
    for coord in (pipe.geom.coords[0], pipe.geom.coords[-1]):
        split_pipe_at(
            Point(*coord, srid=pipe.geom.srid), pipe.project_id, exclude=[pipe.uuid]
        )


def _geojson_3857(geom: GEOSGeometry) -> dict:
    """GeoJSON dict of a geometry in EPSG:3857."""
    import json

    from apps.water.serializers import _to_3857

    return json.loads(geom.transform(_to_3857(geom.srid), clone=True).geojson)


def shutoff_simulation(pipe: HeatPipe) -> dict:
    """Which valves isolate a damaged pipe, and what loses its supply.

    1. Walk the network from the damaged pipe across shared end points; any
       valve on a node stops the walk. This is the section that has to be
       drained.
    2. For each open valve on the border, look beyond it: if a supply source
       (heating plant, CHP, feed point) is reachable there without
       passing the section, the valve has to be closed. If not, the part
       beyond it is fed only through the section and loses its supply too,
       so it is added to the affected area and the valve can stay open.
       Without any source in the project, every open border valve is closed.

    Args:
        pipe: The damaged pipe.

    Returns:
        dict: ``valves`` to close, affected ``pipes`` and ``connections``,
            and ``totals`` (counts, length, residential units).
    """
    pipes = list(
        HeatPipe.objects.filter(project_id=pipe.project_id).only(
            "uuid", "geom", "name", "diameter_dn", "length"
        )
    )
    by_uuid = {p.uuid: p for p in pipes}
    nodes: dict[tuple[int, int], list] = defaultdict(list)
    pipe_nodes: dict = {}
    for p in pipes:
        ends = (node_key(*p.geom.coords[0]), node_key(*p.geom.coords[-1]))
        pipe_nodes[p.uuid] = ends
        for key in ends:
            nodes[key].append(p.uuid)

    valves: dict[tuple[int, int], HeatFitting] = {}
    for fitting in HeatFitting.objects.filter(
        project_id=pipe.project_id, fitting_type__is_valve=True
    ).select_related("fitting_type"):
        key = node_key(fitting.geom.x, fitting.geom.y)
        if key in nodes:
            valves[key] = fitting

    sources = {
        node_key(s.geom.x, s.geom.y)
        for s in HeatStructure.objects.filter(
            project_id=pipe.project_id, structure_type__is_source=True
        )
    }

    def walk(start_pipes, blocked, stop_at_open_valves):
        """Pipes reachable from ``start_pipes``; returns (pipes, border valve nodes, nodes)."""
        seen = set(start_pipes)
        queue = deque(start_pipes)
        border, visited_nodes = set(), set()
        while queue:
            current = queue.popleft()
            for key in pipe_nodes[current]:
                visited_nodes.add(key)
                valve = valves.get(key)
                if valve is not None and (
                    stop_at_open_valves or not valve.normally_open
                ):
                    border.add(key)
                    continue
                for neighbour in nodes[key]:
                    if neighbour not in seen and neighbour not in blocked:
                        seen.add(neighbour)
                        queue.append(neighbour)
        return seen, border, visited_nodes

    section, border, _ = walk([pipe.uuid], set(), stop_at_open_valves=True)
    affected = set(section)
    to_close: dict = {}
    for key in border:
        valve = valves[key]
        if not valve.normally_open:
            continue
        beyond = [u for u in nodes[key] if u not in section]
        if not sources:
            to_close[valve.uuid] = valve
            continue
        reach, _, reach_nodes = walk(beyond, section, stop_at_open_valves=False)
        if reach_nodes & sources:
            to_close[valve.uuid] = valve
        else:
            affected |= reach

    affected_pipes = [by_uuid[u] for u in affected]
    multi = MultiLineString([p.geom for p in affected_pipes], srid=pipe.geom.srid)
    connections = list(
        HeatSubstation.objects.filter(
            project_id=pipe.project_id, geom__dwithin=(multi, CONNECTION_TOLERANCE)
        ).select_related("address")
    )
    address_ids = {c.address_id for c in connections if c.address_id}
    units = ResidentialUnit.objects.filter(uuid_address__in=address_ids).count()

    def address_label(conn):
        a = conn.address
        if a is None:
            return None
        suffix = a.house_number_suffix or ""
        return f"{a.street} {a.housenumber}{suffix}"

    return {
        "pipe": str(pipe.uuid),
        "valves": [
            {
                "uuid": str(v.uuid),
                "name": v.name,
                "fitting_type": v.fitting_type.fitting_type,
                "diameter_dn": v.diameter_dn,
                "geometry": _geojson_3857(v.geom),
            }
            for v in sorted(to_close.values(), key=lambda v: v.name or "")
        ],
        "pipes": [
            {"uuid": str(p.uuid), "geometry": _geojson_3857(p.geom)}
            for p in affected_pipes
        ],
        "connections": [
            {
                "uuid": str(c.uuid),
                "name": c.name,
                "address": address_label(c),
                "connected_load_kw": c.connected_load_kw,
                "geometry": _geojson_3857(c.geom),
            }
            for c in sorted(
                connections,
                key=lambda c: (c.address.street, c.address.housenumber)
                if c.address
                else ("", 0),
            )
        ],
        "totals": {
            "valves": len(to_close),
            "pipes": len(affected_pipes),
            "length": round(sum(p.geom.length for p in affected_pipes), 1),
            "connections": len(connections),
            "addresses": len(address_ids),
            "residential_units": units,
            "connected_load_kw": round(
                sum(c.connected_load_kw or 0 for c in connections), 1
            ),
        },
    }


def load_balance(project_id: int) -> dict:
    """Connected load carried by every pipe, from the substations back to the sources.

    Each substation is attached to the pipe it touches (within 1 m). Its
    connected load is added to that pipe and to every pipe on the shortest
    way from there to the nearest heat source, so a pipe carries the sum of
    all substations it supplies (no simultaneity factor). Without sources the
    loads stay on the attached pipes only.

    Returns:
        dict: ``pipes`` (uuid -> {load_kw, substations}), ``sources`` with the
            load each one supplies, and ``totals``.
    """
    import heapq

    pipes = list(
        HeatPipe.objects.filter(project_id=project_id).only("uuid", "geom", "length")
    )
    ends = {}
    adjacency: dict[tuple[int, int], list] = defaultdict(list)
    for p in pipes:
        a = node_key(*p.geom.coords[0])
        b = node_key(*p.geom.coords[-1])
        ends[p.uuid] = (a, b)
        adjacency[a].append((p, b))
        adjacency[b].append((p, a))

    sources = list(
        HeatStructure.objects.filter(
            project_id=project_id, structure_type__is_source=True
        )
    )
    source_of_node = {node_key(s.geom.x, s.geom.y): s for s in sources}
    dist: dict = {}
    parent: dict = {}  # node -> (pipe, previous node)
    origin: dict = {}  # node -> source
    heap = []
    for key, source in source_of_node.items():
        if key in adjacency:
            dist[key] = 0.0
            origin[key] = source
            heap.append((0.0, id(source), key))
    heapq.heapify(heap)
    while heap:
        d, _, node = heapq.heappop(heap)
        if d > dist.get(node, float("inf")):
            continue
        for pipe, nxt in adjacency[node]:
            nd = d + pipe.geom.length
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                parent[nxt] = (pipe, node)
                origin[nxt] = origin[node]
                heapq.heappush(heap, (nd, id(pipe), nxt))

    load = defaultdict(float)
    count = defaultdict(int)
    supplied = defaultdict(float)
    by_uuid = {p.uuid: p for p in pipes}
    substations = list(HeatSubstation.objects.filter(project_id=project_id))
    total = 0.0
    attached = 0
    for station in substations:
        kw = station.connected_load_kw or 0.0
        total += kw
        near = (
            HeatPipe.objects.filter(
                project_id=project_id,
                geom__dwithin=(station.geom, CONNECTION_TOLERANCE),
            )
            .values_list("uuid", flat=True)
            .first()
        )
        if near is None:
            continue
        attached += 1
        pipe = by_uuid[near]
        a, b = ends[pipe.uuid]
        load[pipe.uuid] += kw
        count[pipe.uuid] += 1
        # walk from the end nearer to a source back to it
        node = a if dist.get(a, float("inf")) <= dist.get(b, float("inf")) else b
        if node in origin:
            supplied[origin[node].uuid] += kw
        seen = {pipe.uuid}
        while node in parent:
            upstream, node = parent[node]
            if upstream.uuid in seen:
                break
            seen.add(upstream.uuid)
            load[upstream.uuid] += kw
            count[upstream.uuid] += 1

    return {
        "pipes": {
            str(uuid): {"load_kw": round(kw, 1), "substations": count[uuid]}
            for uuid, kw in load.items()
        },
        "sources": [
            {
                "uuid": str(s.uuid),
                "name": s.name,
                "capacity_kw": s.capacity_kw,
                "load_kw": round(supplied.get(s.uuid, 0.0), 1),
                "geometry": _geojson_3857(s.geom),
            }
            for s in sources
        ],
        "totals": {
            "substations": len(substations),
            "attached": attached,
            "connected_load_kw": round(total, 1),
            "capacity_kw": round(sum(s.capacity_kw or 0 for s in sources), 1),
        },
    }
