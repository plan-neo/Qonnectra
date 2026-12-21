"""Tests for the multi-line layout (order, joins, snapping)."""

from apps.api.multiline import Connection, layout_lines, orient


def row(trench, conduit, coords, name=None, single=False, color=None):
    """One trench/conduit pair as the view passes it to the layout."""
    return {
        "trench": trench,
        "conduit": conduit,
        "coords": coords,
        "name": name or conduit,
        "single": single,
        "color": color,
        "color2": None,
    }


def by_key(layout):
    return {(line.trench, line.conduit): line for line in layout.lines}


def test_orient_matches_frontend_rule():
    """East-west lines are reversed, mostly vertical ones point north."""
    assert orient([(10, 0), (0, 0)]) == [(0, 0), (10, 0)]
    assert orient([(0, 10), (1, 0)]) == [(1, 0), (0, 10)]


def test_turning_conduit_goes_to_the_turn_side():
    """A conduit that turns left at the end of a trench lies on the left."""
    trunk = [(0, 0), (100, 0)]
    rows = [
        row("T1", "A", trunk),
        row("T1", "B", trunk),
        row("T1", "C", trunk),
        row("T2", "A", [(100, 0), (200, 0)]),
        row("T2", "B", [(100, 0), (200, 0)]),
        row("T3", "C", [(100, 0), (100, 100)]),  # turns north = left
    ]
    lines = by_key(layout_lines(rows))
    assert lines[("T1", "C")].u == 1.0  # leftmost
    # A and B keep their order through the junction.
    assert (lines[("T1", "A")].u < lines[("T1", "B")].u) == (
        lines[("T2", "A")].u < lines[("T2", "B")].u
    )


def test_neighbour_links_and_relative_offsets():
    """A line knows the next vertex and offset of its conduit across a node."""
    rows = [
        row("T1", "A", [(0, 0), (100, 0)]),
        row("T1", "B", [(0, 0), (100, 0)]),
        # Second trench digitised backwards: its frame is flipped.
        row("T2", "A", [(200, 0), (100, 0)]),
        row("T2", "B", [(200, 0), (100, 0)]),
    ]
    lines = by_key(layout_lines(rows))
    a1, a2 = lines[("T1", "A")], lines[("T2", "A")]
    assert a1.next[:2] == [200.0, 0.0]
    assert a1.next[2] == a2.u
    assert a2.prev[:2] == [0.0, 0.0]
    assert a2.prev[2] == a1.u
    assert a1.prev is None and a2.next is None


def test_house_connection_snaps_to_parent_conduit():
    """A house connection ends on the bundle line it branches off."""
    trunk = [(0, 0), (100, 0)]
    rows = [
        row("T1", "A", trunk, color="#dc2626"),
        row("T1", "B", trunk, color="#2563eb"),
        row("H", "HA", [(50, -30), (100, 0)], single=True),
    ]
    conn = Connection("B", "T1", "HA", "H", (100.0, 0.0))
    lines = by_key(layout_lines(rows, [conn]))
    house = lines[("H", "HA")]
    b = lines[("T1", "B")]
    assert house.snap_end is not None and house.snap_start is None
    assert house.snap_end[4] == b.u
    assert house.parent_color == "#2563eb"


def test_single_tube_without_connection_snaps_to_facing_line():
    """Without a recorded connection the bundle line facing the tube is used."""
    trunk = [(0, 0), (100, 0)]
    rows = [
        row("T1", "A", trunk),
        row("T1", "B", trunk),
        row("H", "HA", [(100, 0), (100, -40)], single=True),  # house to the south
    ]
    lines = by_key(layout_lines(rows))
    house = lines[("H", "HA")]
    southern = min(lines[("T1", "A")].u, lines[("T1", "B")].u)
    snap = house.snap_start or house.snap_end
    assert snap[4] == southern


def test_branch_points_between_bundles():
    """Microduct connections between two bundles mark a branch point."""
    rows = [
        row("T1", "A", [(0, 0), (100, 0)]),
        row("T2", "B", [(100, 0), (100, 100)]),
        row("H", "HA", [(0, 0), (0, -20)], single=True),
    ]
    conns = [
        Connection("A", "T1", "B", "T2", (100.0, 0.0)),
        Connection("A", "T1", "HA", "H", (0.0, 0.0)),
    ]
    layout = layout_lines(rows, conns)
    assert layout.branch_points == [(100.0, 0.0)]
