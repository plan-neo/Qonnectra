"""Layout of the multi-line map display (Mehrstrichdarstellung).

Every conduit of a trench is drawn as its own line beside the trench axis.
The frontend offsets the lines by a fixed number of screen pixels, so the
backend only decides the *order* of the lines and tells every line what it
has to connect to:

* ``u`` is the lateral position of the line in its trench, in multiples of
  the line spacing, positive to the left of the (canonically oriented)
  trench geometry.
* ``prev`` / ``next`` describe the same conduit in the neighbouring trench
  at the start / end node: the next vertex of that trench and its ``u``
  relative to the direction of travel. The frontend joins both offset lines
  at their intersection, so a conduit runs as one continuous line through
  junctions, even where its position in the bundle changes.
* ``snap_start`` / ``snap_end`` connect a line that ends at a node to the
  offset line of another conduit, e.g. a house connection to the conduit
  bundle (Rohrverband) it branches off. The parent comes from the microduct
  connections at that node; single tubes without one snap to the outermost
  bundle line facing them.

The order of the lines is chosen so that lines do not cross: a conduit that
turns left at the end of a trench is placed on the left, one that came from
the right on the right, and conduits that run straight through keep the
order of the trench they came from.
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass, field

Coord = tuple[float, float]

# Endpoints closer than this (EPSG:3857 metres) are the same node.
NODE_PRECISION = 0.1
# A microduct connection node must be this close to the end of a line.
SNAP_TOLERANCE = 10.0


@dataclass
class Line:
    """One conduit in one trench."""

    trench: str
    conduit: str
    coords: list[Coord]
    props: dict
    u: float = 0.0
    slot: int = 0
    slot_count: int = 1
    prev: list[float] | None = None
    next: list[float] | None = None
    snap_start: list[float] | None = None
    snap_end: list[float] | None = None
    parent_color: str | None = None
    parent_color2: str | None = None


@dataclass
class Connection:
    """A microduct connection between two conduits at a node."""

    from_conduit: str
    from_trench: str
    to_conduit: str
    to_trench: str
    point: Coord


@dataclass
class Layout:
    """Result of :func:`layout_lines`."""

    lines: list[Line]
    branch_points: list[Coord] = field(default_factory=list)


def orient(coords: list[Coord]) -> list[Coord]:
    """Orient a line west to east (south to north when mostly vertical).

    Must match ``orientLine`` in the frontend.

    Args:
        coords: Line coordinates.

    Returns:
        The coordinates, reversed when needed.
    """
    if len(coords) < 2:
        return coords
    dx = coords[-1][0] - coords[0][0]
    dy = coords[-1][1] - coords[0][1]
    reverse = dx < 0 if abs(dx) >= abs(dy) else dy < 0
    return list(reversed(coords)) if reverse else coords


def _key(point: Coord) -> tuple[int, int]:
    return (round(point[0] / NODE_PRECISION), round(point[1] / NODE_PRECISION))


def _unit(a: Coord, b: Coord) -> Coord:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    return (dx / length, dy / length)


def _cross(a: Coord, b: Coord) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _dot(a: Coord, b: Coord) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _out_dir(coords: list[Coord], end: int) -> Coord:
    """Unit vector from the node at ``end`` (0 = start, 1 = end) into the line."""
    return _unit(coords[0], coords[1]) if end == 0 else _unit(coords[-1], coords[-2])


def _near_vertex(coords: list[Coord], end: int) -> Coord:
    """The vertex next to the node at ``end``."""
    return coords[1] if end == 0 else coords[-2]


def _nearest_segment(coords: list[Coord], point: Coord) -> tuple[Coord, Coord]:
    """The segment of ``coords`` closest to ``point``."""
    best, best_d = (coords[0], coords[1]), math.inf
    for a, b in zip(coords, coords[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length2 = dx * dx + dy * dy or 1.0
        t = max(
            0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length2)
        )
        d = math.hypot(a[0] + t * dx - point[0], a[1] + t * dy - point[1])
        if d < best_d:
            best, best_d = (a, b), d
    return best


def layout_lines(
    rows: list[dict],
    connections: list[Connection] | None = None,
) -> Layout:
    """Order the conduit lines of every trench and link them across nodes.

    Args:
        rows: One dict per trench/conduit pair with ``trench``, ``conduit``,
            ``coords`` (EPSG:3857, any direction), ``name``, ``single``
            (True for single tubes such as house connections), ``color`` and
            ``color2`` (display colours or None) plus any other properties.
        connections: Microduct connections between different conduits.

    Returns:
        The lines with order, neighbours and snap targets, and the branch
        points of conduit bundles.
    """
    connections = connections or []
    lines: dict[tuple[str, str], Line] = {}
    trench_lines: dict[str, list[Line]] = defaultdict(list)
    trench_coords: dict[str, list[Coord]] = {}

    for row in rows:
        coords = [(float(x), float(y)) for x, y, *_ in row["coords"]]
        if len(coords) < 2:
            continue
        coords = trench_coords.setdefault(row["trench"], orient(coords))
        key = (row["trench"], row["conduit"])
        if key in lines:
            continue
        line = Line(row["trench"], row["conduit"], coords, row)
        lines[key] = line
        trench_lines[row["trench"]].append(line)

    # Which lines of a conduit meet at a node, and which trenches touch a node.
    at_node: dict[tuple[str, tuple[int, int]], list[tuple[str, int]]] = defaultdict(
        list
    )
    node_trenches: dict[tuple[int, int], set[str]] = defaultdict(set)
    ends: dict[str, tuple[tuple[int, int], tuple[int, int]]] = {}
    for trench, coords in trench_coords.items():
        ends[trench] = (_key(coords[0]), _key(coords[-1]))
        for end in (0, 1):
            node_trenches[ends[trench][end]].add(trench)
    for line in lines.values():
        for end in (0, 1):
            at_node[(line.conduit, ends[line.trench][end])].append((line.trench, end))

    def neighbour(line: Line, end: int) -> tuple[str, int] | None:
        """The same conduit in the next trench at ``end``; the straightest one."""
        others = [
            item
            for item in at_node[(line.conduit, ends[line.trench][end])]
            if item[0] != line.trench
        ]
        if not others:
            return None
        here = _out_dir(line.coords, end)
        return min(
            others,
            key=lambda item: _dot(here, _out_dir(trench_coords[item[0]], item[1])),
        )

    neighbours = {
        key: (neighbour(line, 0), neighbour(line, 1)) for key, line in lines.items()
    }

    def turn(line: Line) -> float:
        """Signed sum of the turns at both ends (left positive)."""
        total = 0.0
        prev, nxt = neighbours[(line.trench, line.conduit)]
        if prev:
            came = _out_dir(trench_coords[prev[0]], prev[1])
            total += _cross((-came[0], -came[1]), _out_dir(line.coords, 0))
        if nxt:
            here = _out_dir(line.coords, 1)
            total += _cross(
                (-here[0], -here[1]), _out_dir(trench_coords[nxt[0]], nxt[1])
            )
        return round(total, 2)

    def relative_u(other: tuple[str, int], end: int, conduit: str) -> float | None:
        """``u`` of a neighbouring line in the travel frame of this trench."""
        neighbour_line = lines.get((other[0], conduit))
        if neighbour_line is None or (other[0], conduit) not in assigned:
            return None
        trench_end = other[1]
        # Travel runs into the node at our start and out of it at our end.
        same = trench_end == 1 if end == 0 else trench_end == 0
        return neighbour_line.u if same else -neighbour_line.u

    # Order the bundles, spreading from the busiest trench outwards so that
    # straight-through conduits inherit the order of the trench before.
    assigned: set[tuple[str, str]] = set()
    seeds = sorted(trench_lines, key=lambda t: (-len(trench_lines[t]), t))
    visited: set[str] = set()
    for seed in seeds:
        if seed in visited:
            continue
        queue = deque([seed])
        visited.add(seed)
        while queue:
            trench = queue.popleft()
            bundle = trench_lines[trench]
            keys = {}
            for line in bundle:
                inherited = []
                for end, other in enumerate(neighbours[(line.trench, line.conduit)]):
                    if other:
                        value = relative_u(other, end, line.conduit)
                        if value is not None:
                            inherited.append(value)
                keys[line.conduit] = (
                    turn(line),
                    sum(inherited) / len(inherited) if inherited else 0.0,
                    str(line.props.get("name") or ""),
                    line.conduit,
                )
            bundle.sort(key=lambda item: keys[item.conduit])
            count = len(bundle)
            for slot, line in enumerate(bundle):
                line.slot, line.slot_count = slot, count
                line.u = slot - (count - 1) / 2
                assigned.add((line.trench, line.conduit))
            for node in ends[trench]:
                for other in sorted(node_trenches[node]):
                    if other not in visited and other in trench_lines:
                        visited.add(other)
                        queue.append(other)

    # Links to the same conduit in the neighbouring trenches.
    for key, line in lines.items():
        prev, nxt = neighbours[key]
        if prev:
            vertex = _near_vertex(trench_coords[prev[0]], prev[1])
            u = relative_u(prev, 0, line.conduit)
            line.prev = [vertex[0], vertex[1], u or 0.0]
        if nxt:
            vertex = _near_vertex(trench_coords[nxt[0]], nxt[1])
            u = relative_u(nxt, 1, line.conduit)
            line.next = [vertex[0], vertex[1], u or 0.0]

    # Lines that end at a node snap to the conduit they branch off.
    by_child: dict[tuple[str, str], list[Connection]] = defaultdict(list)
    for conn in connections:
        if conn.from_conduit != conn.to_conduit:
            by_child[(conn.to_trench, conn.to_conduit)].append(conn)

    def snap_target(parent: Line, point: Coord) -> list[float]:
        a, b = _nearest_segment(parent.coords, point)
        return [a[0], a[1], b[0], b[1], parent.u]

    for key, line in lines.items():
        for end in (0, 1):
            if neighbours[key][end]:
                continue
            node = line.coords[0] if end == 0 else line.coords[-1]
            parent = None
            for conn in by_child.get(key, []):
                candidate = lines.get((conn.from_trench, conn.from_conduit))
                if candidate is None:
                    continue
                if math.hypot(conn.point[0] - node[0], conn.point[1] - node[1]) > (
                    SNAP_TOLERANCE
                ):
                    continue
                parent = candidate
                break
            if parent is None and line.props.get("single"):
                # No connection recorded: the bundle line facing the tube.
                into = _out_dir(line.coords, end)
                best = -math.inf
                for trench in node_trenches[_key(node)]:
                    if trench == line.trench:
                        continue
                    for candidate in trench_lines.get(trench, []):
                        if candidate.props.get("single"):
                            continue
                        a, b = _nearest_segment(candidate.coords, node)
                        d = _unit(a, b)
                        side = _dot((-d[1] * candidate.u, d[0] * candidate.u), into)
                        if side > best:
                            best, parent = side, candidate
            if parent is None:
                continue
            target = snap_target(parent, node)
            if end == 0:
                line.snap_start = target
            else:
                line.snap_end = target
            if line.parent_color is None:
                line.parent_color = parent.props.get("color")
                line.parent_color2 = parent.props.get("color2")

    branch_points: list[Coord] = []
    seen: set[tuple[int, int]] = set()
    for conn in connections:
        if conn.from_conduit == conn.to_conduit:
            continue
        parent = lines.get((conn.from_trench, conn.from_conduit))
        child = lines.get((conn.to_trench, conn.to_conduit))
        if not parent or not child:
            continue
        if parent.props.get("single") or child.props.get("single"):
            continue
        node_key = _key(conn.point)
        if node_key not in seen:
            seen.add(node_key)
            branch_points.append(conn.point)

    return Layout(list(lines.values()), branch_points)
