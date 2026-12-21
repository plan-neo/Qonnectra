"""Tests for the sewer network API, topology and flow path analysis."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.sewer.models import (
    SewerDamage,
    SewerManhole,
    SewerPipe,
    SewerServiceConnection,
    SewerStructure,
    SewerStructureType,
)
from apps.sewer.services import flow_trace

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


def to3857(*coords):
    """Project local metres (from X0/Y0) to an EPSG:3857 coordinate list."""
    line = LineString([(X0 + x, Y0 + y) for x, y in coords], srid=SRID)
    return [list(c) for c in line.transform(3857, clone=True).coords]


def pt(x, y):
    return Point(X0 + x, Y0 + y, srid=SRID)


@pytest.fixture(autouse=True)
def lookups(db):
    """The default lookups (a flushed test database may lack the seed data)."""
    SewerStructureType.objects.get_or_create(
        structure_type="Kläranlage", defaults={"is_outlet": True}
    )
    SewerStructureType.objects.get_or_create(
        structure_type="Pumpwerk", defaults={"is_outlet": False}
    )


@pytest.fixture
def project(db):
    """A project with a flag."""
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    return Projects.objects.create(project="Abwasser-Test")


@pytest.fixture
def client(db):
    """Superuser API client."""
    admin = get_user_model().objects.create_superuser("sadmin", "s@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


def make_pipe(project, *coords, **kwargs):
    """Sewer from local metre coordinates (first point upstream)."""
    return SewerPipe.objects.create(
        project=project,
        geom=LineString([(X0 + x, Y0 + y) for x, y in coords], srid=SRID),
        **kwargs,
    )


def make_manhole(project, x, y, **kwargs):
    return SewerManhole.objects.create(project=project, geom=pt(x, y), **kwargs)


@pytest.fixture
def network(project):
    """Two branches joining at M3 and draining to a treatment plant.

    M1 -> M3, M2 -> M3, M3 -> M4 -> KA; a house connection on each branch.
    """
    m = {
        "M1": make_manhole(project, 0, 100, name="M1"),
        "M2": make_manhole(project, 100, 100, name="M2"),
        "M3": make_manhole(project, 50, 50, name="M3"),
        "M4": make_manhole(project, 50, 0, name="M4"),
    }
    p = {
        "a": make_pipe(project, (0, 100), (50, 50), name="a"),
        "b": make_pipe(project, (100, 100), (50, 50), name="b"),
        "c": make_pipe(project, (50, 50), (50, 0), name="c"),
        "d": make_pipe(project, (50, 0), (50, -40), name="d"),
    }
    SewerStructure.objects.create(
        project=project,
        name="KA",
        structure_type=SewerStructureType.objects.get(structure_type="Kläranlage"),
        geom=pt(50, -40),
    )
    SewerServiceConnection.objects.create(
        project=project,
        name="HA a",
        geom=LineString([(X0 + 5, Y0 + 80), (X0 + 25, Y0 + 75)], srid=SRID),
    )
    SewerServiceConnection.objects.create(
        project=project,
        name="HA b",
        geom=LineString([(X0 + 95, Y0 + 80), (X0 + 75, Y0 + 75)], srid=SRID),
    )
    return m, p


def test_slope_and_length_from_inverts(project):
    pipe = make_pipe(project, (0, 0), (40, 0), invert_start=10.0, invert_end=9.8)
    assert pipe.length == pytest.approx(40)
    assert pipe.slope == pytest.approx(5.0)  # 0.2 m over 40 m = 5 ‰


def test_flow_downstream_reaches_treatment_plant(project, network):
    m, p = network
    result = flow_trace(project.id, "down", manhole=m["M1"])
    names = {x["name"] for x in result["manholes"]}
    assert result["totals"]["pipes"] == 3  # a, c, d
    assert {"M1", "M3", "M4"} <= names and "M2" not in names
    assert result["structures"][0]["name"] == "KA"
    assert result["structures"][0]["is_outlet"] is True


def test_flow_upstream_gives_catchment(project, network):
    _, p = network
    result = flow_trace(project.id, "up", pipe=p["c"])
    assert result["totals"]["pipes"] == 3  # c, a, b
    assert result["totals"]["connections"] == 2


def test_flow_view(client, project, network):
    _, p = network
    res = client.get(f"/api/v1/sewer/flow/?pipe={p['b'].uuid}&direction=down")
    assert res.status_code == 200
    assert res.json()["totals"]["pipes"] == 3  # b, c, d
    assert client.get("/api/v1/sewer/flow/?pipe=nope").status_code == 404
    bad = client.get(f"/api/v1/sewer/flow/?pipe={p['b'].uuid}&direction=sideways")
    assert bad.status_code == 400


def test_drawn_sewer_links_manholes(client, project):
    up = make_manhole(project, 0, 0, name="S1", invert_level=12.0)
    down = make_manhole(project, 30, 0, name="S2", invert_level=11.7)
    res = client.post(
        "/api/v1/sewer/pipes/",
        {
            "project": project.id,
            "geometry": {"type": "LineString", "coordinates": to3857((0, 0), (30, 0))},
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["manhole_upstream"] == str(up.uuid)
    assert body["manhole_downstream"] == str(down.uuid)
    assert body["slope"] == pytest.approx(10.0, abs=0.2)


def test_manhole_on_sewer_splits_it(client, project):
    make_pipe(project, (0, 0), (40, 0), invert_start=10.0, invert_end=9.6)
    res = client.post(
        "/api/v1/sewer/manholes/",
        {
            "project": project.id,
            "geometry": {"type": "Point", "coordinates": to3857((20, 0.2), (21, 0))[0]},
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    pipes = SewerPipe.objects.filter(project=project).order_by("invert_start")
    assert pipes.count() == 2
    lower, upper = pipes
    assert upper.invert_end == pytest.approx(9.8)
    assert lower.invert_start == pytest.approx(9.8)
    assert upper.manhole_downstream_id == lower.manhole_upstream_id


def test_damage_snaps_onto_sewer(client, project):
    pipe = make_pipe(project, (0, 0), (40, 0))
    res = client.post(
        "/api/v1/sewer/damages/",
        {
            "project": project.id,
            "code": "BAB",
            "condition_class": 2,
            "geometry": {"type": "Point", "coordinates": to3857((12, 1.5), (13, 0))[0]},
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    damage = SewerDamage.objects.get()
    assert damage.pipe_id == pipe.uuid
    assert damage.position == pytest.approx(12, abs=0.1)


def test_map_and_lookups(client, project, network):
    res = client.get(f"/api/v1/sewer/map/?kind=pipe&project={project.id}")
    assert res.status_code == 200
    feats = res.json()["features"]
    assert len(feats) == 4 and feats[0]["properties"]["kind"] == "pipe"
    assert client.get("/api/v1/sewer/map/?kind=nope").status_code == 400
    lookups = client.get("/api/v1/sewer/lookups/").json()
    assert {s["id"] for s in lookups["systems"]} == {"foul", "storm", "combined"}
    assert any(c["id"] == "BBA" for c in lookups["damage_codes"])
    extent = client.get(f"/api/v1/sewer/extent/?project={project.id}").json()
    assert extent["extent"] is not None
