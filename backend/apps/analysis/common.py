"""Shared helpers and the uniform result format of the analyses.

Every analysis returns a dict the frontend renders without knowing the
analysis:

* ``features``: GeoJSON features in EPSG:3857; ``properties`` may carry
  ``color``, ``width`` (lines), ``radius`` (points), ``fill`` (polygons),
  ``label`` (tooltip) and ``z`` (draw order).
* ``legend``: ``[{"color", "label"}]``.
* ``stats``: ``[{"label", "value"}]`` key figures.
* ``tables``: ``[{"title", "columns", "rows"}]``; a row may name the index of
  its feature in ``features`` under ``"_feature"`` and an ``"_action"`` id.
* optional extras such as ``profile`` (longitudinal section).
"""

from __future__ import annotations

import json
import math
from collections import defaultdict

from django.contrib.gis.geos import GEOSGeometry, Point

GREEN = "#16a34a"
YELLOW = "#eab308"
ORANGE = "#ea580c"
RED = "#dc2626"
GREY = "#9ca3af"
BLUE = "#2563eb"
DARK = "#1f2937"


def node_key(x: float, y: float) -> tuple[int, int]:
    """Endpoints within 10 cm are the same node."""
    return (round(x * 10), round(y * 10))


def geojson(geom) -> dict | None:
    """GeoJSON of a geometry in EPSG:3857 (uses ``geom_3857`` when given one)."""
    if geom is None:
        return None
    if geom.srid != 3857:
        geom = geom.transform(3857, clone=True)
    return json.loads(geom.geojson)


def feature(geom, **props) -> dict:
    return {"type": "Feature", "geometry": geojson(geom), "properties": props}


def result(features=None, legend=None, stats=None, tables=None, **extra) -> dict:
    return {
        "features": features or [],
        "legend": legend or [],
        "stats": stats or [],
        "tables": tables or [],
        **extra,
    }


def point_from_3857(x: float, y: float, srid: int) -> Point:
    """A clicked map point (EPSG:3857) in the project SRID."""
    p = Point(float(x), float(y), srid=3857)
    p.transform(srid)
    return p


def fmt(value: float, digits: int = 0) -> str:
    """German number format."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def classify(value, stops, colors, below=None):
    """Colour of ``value``: ``colors[i]`` for the first ``stops[i]`` it is below."""
    if value is None:
        return below or GREY
    for stop, color in zip(stops, colors):
        if value < stop:
            return color
    return colors[-1]


class LineGraph:
    """Undirected graph of line features keyed by their end nodes."""

    def __init__(self, items, geom=lambda item: item.geom):
        self.items = list(items)
        self.ends = {}
        self.adjacency: dict[tuple, list] = defaultdict(list)
        for item in self.items:
            coords = geom(item).coords
            a = node_key(*coords[0][:2])
            b = node_key(*coords[-1][:2])
            self.ends[item.pk] = (a, b)
            self.adjacency[a].append((item, b))
            self.adjacency[b].append((item, a))

    def shortest_tree(self, roots, length=lambda item: item.geom.length):
        """Dijkstra from ``roots``: ``dist`` per node, ``parent`` node -> (item, node)."""
        import heapq

        dist, parent, heap = {}, {}, []
        for root in roots:
            if root in self.adjacency and root not in dist:
                dist[root] = 0.0
                heap.append((0.0, 0, root))
        heapq.heapify(heap)
        counter = 1
        while heap:
            d, _, node = heapq.heappop(heap)
            if d > dist.get(node, math.inf):
                continue
            for item, nxt in self.adjacency[node]:
                nd = d + length(item)
                if nd < dist.get(nxt, math.inf):
                    dist[nxt] = nd
                    parent[nxt] = (item, node)
                    heapq.heappush(heap, (nd, counter, nxt))
                    counter += 1
        return dist, parent

    def nearest_node_of(self, item, point) -> tuple:
        """The end node of ``item`` nearer to ``point``."""
        a, b = self.ends[item.pk]
        pa = (a[0] / 10, a[1] / 10)
        pb = (b[0] / 10, b[1] / 10)
        da = math.hypot(pa[0] - point.x, pa[1] - point.y)
        db = math.hypot(pb[0] - point.x, pb[1] - point.y)
        return a if da <= db else b


def nearest_line(lines_qs, point: GEOSGeometry, max_distance: float):
    """Nearest line of a queryset within ``max_distance`` metres, or None."""
    from django.contrib.gis.db.models.functions import Distance

    return (
        lines_qs.filter(geom__dwithin=(point, max_distance))
        .annotate(d=Distance("geom", point))
        .order_by("d")
        .first()
    )


def accumulate_on_tree(parent, start_nodes_with_value):
    """Add each value to every tree edge from its node back to the root.

    Returns ``{item_pk: total}``.
    """
    total = defaultdict(float)
    count = defaultdict(int)
    for node, value in start_nodes_with_value:
        seen = set()
        while node in parent:
            item, prev = parent[node]
            if item.pk in seen:
                break
            seen.add(item.pk)
            total[item.pk] += value
            count[item.pk] += 1
            node = prev
    return total, count
