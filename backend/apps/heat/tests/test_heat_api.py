"""Tests for the heating network API, topology and shut-off simulation."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.heat.models import (
    HeatFitting,
    HeatFittingType,
    HeatPipe,
    HeatStructure,
    HeatStructureType,
    HeatSubstation,
)
from apps.heat.services import load_balance, shutoff_simulation

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


def to3857(*coords):
    """Project local metres (from X0/Y0) to an EPSG:3857 coordinate list."""
    line = LineString([(X0 + x, Y0 + y) for x, y in coords], srid=SRID)
    return [list(c) for c in line.transform(3857, clone=True).coords]


@pytest.fixture(autouse=True)
def lookups(db):
    """The default lookups (a flushed test database may lack the seed data)."""
    for name, is_valve in (("Absperrarmatur", True), ("Hydrant Unterflur", False)):
        HeatFittingType.objects.get_or_create(
            fitting_type=name, defaults={"is_valve": is_valve}
        )
    HeatStructureType.objects.get_or_create(
        structure_type="Heizwerk", defaults={"is_source": True}
    )


@pytest.fixture
def project(db):
    """A project with a flag."""
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    return Projects.objects.create(project="Waerme-Test")


@pytest.fixture
def client(db):
    """Superuser API client."""
    admin = get_user_model().objects.create_superuser("hadmin", "h@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


def make_pipe(project, *coords, **kwargs):
    """Pipe from local metre coordinates."""
    return HeatPipe.objects.create(
        project=project,
        geom=LineString([(X0 + x, Y0 + y) for x, y in coords], srid=SRID),
        **kwargs,
    )


def make_valve(project, x, y, open_=True):
    """Valve at local metre coordinates."""
    return HeatFitting.objects.create(
        project=project,
        fitting_type=HeatFittingType.objects.get(fitting_type="Absperrarmatur"),
        geom=Point(X0 + x, Y0 + y, srid=SRID),
        normally_open=open_,
        name=f"S {x:.0f}",
    )


def make_source(project, x, y):
    """Reservoir at local metre coordinates."""
    return HeatStructure.objects.create(
        project=project,
        structure_type=HeatStructureType.objects.get(structure_type="Heizwerk"),
        geom=Point(X0 + x, Y0 + y, srid=SRID),
    )


@pytest.mark.django_db
class TestPipeApi:
    """Creating pipes and fittings through the API keeps the topology."""

    def test_create_pipe_from_3857_geojson(self, client, project):
        """The geometry arrives in EPSG:3857 and is stored in the project SRID."""
        response = client.post(
            "/api/v1/heat/pipes/",
            {
                "project": project.pk,
                "level": "distribution",
                "geometry": {
                    "type": "LineString",
                    "coordinates": to3857((0, 0), (100, 0)),
                },
            },
            format="json",
        )
        assert response.status_code == 201, response.content
        pipe = HeatPipe.objects.get()
        assert pipe.geom.srid == SRID
        assert pipe.length == pytest.approx(100, abs=0.1)

    def test_fitting_splits_pipe(self, client, project):
        """A valve placed on a pipe cuts it in two at the valve."""
        make_pipe(project, (0, 0), (100, 0))
        valve_type = HeatFittingType.objects.get(fitting_type="Absperrarmatur")
        point = Point(X0 + 40, Y0 + 0.2, srid=SRID).transform(3857, clone=True)
        response = client.post(
            "/api/v1/heat/fittings/",
            {
                "project": project.pk,
                "fitting_type": valve_type.pk,
                "geometry": {"type": "Point", "coordinates": list(point.coords)},
            },
            format="json",
        )
        assert response.status_code == 201, response.content
        lengths = sorted(round(p.length) for p in HeatPipe.objects.all())
        assert lengths == [40, 60]
        fitting = HeatFitting.objects.get()
        assert fitting.geom.y == pytest.approx(Y0, abs=0.01)

    def test_pipe_end_on_pipe_makes_t_junction(self, client, project):
        """A new pipe ending on another pipe splits that pipe."""
        make_pipe(project, (0, 0), (100, 0))
        client.post(
            "/api/v1/heat/pipes/",
            {
                "project": project.pk,
                "geometry": {
                    "type": "LineString",
                    "coordinates": to3857((30, 50), (30, 0)),
                },
            },
            format="json",
        )
        assert HeatPipe.objects.count() == 3

    def test_map_endpoint(self, client, project):
        """The map endpoint returns GeoJSON features of one kind."""
        make_pipe(project, (0, 0), (100, 0))
        response = client.get(
            "/api/v1/heat/map/",
            {"kind": "pipe", "project": project.pk, "bbox": "-2e7,-2e7,2e7,2e7"},
        )
        assert response.status_code == 200
        feature = response.json()["features"][0]
        assert feature["properties"]["kind"] == "pipe"
        assert feature["geometry"]["type"] == "LineString"
        assert client.get("/api/v1/heat/map/", {"kind": "x"}).status_code == 400

    def test_lookups(self, client):
        """Lookups list the seeded fitting types."""
        data = client.get("/api/v1/heat/lookups/").json()
        assert any(
            t["label"] == "Absperrarmatur" and t["is_valve"]
            for t in data["fitting_types"]
        )
        assert {f["id"] for f in data["levels"]} == {"main", "distribution", "service"}
        assert {f["id"] for f in data["media"]} == {"pair", "supply", "return"}


@pytest.mark.django_db
class TestShutoff:
    """Shut-off simulation on a small network.

    Source(0,0) --A-- V1(50) --B-- J(100) --C-- V2(150) --D-- end(200)
                                    |
                                    E (service) -- connection at (100,20)
    """

    @pytest.fixture
    def network(self, project):
        make_source(project, 0, 0)
        pipes = {
            "A": make_pipe(project, (0, 0), (50, 0)),
            "B": make_pipe(project, (50, 0), (100, 0)),
            "C": make_pipe(project, (100, 0), (150, 0)),
            "D": make_pipe(project, (150, 0), (200, 0)),
            "E": make_pipe(project, (100, 0), (100, 20), level="service"),
        }
        make_valve(project, 50, 0)
        make_valve(project, 150, 0)
        HeatSubstation.objects.create(
            project=project,
            connected_load_kw=120,
            geom=Point(X0 + 100, Y0 + 20, srid=SRID),
        )
        HeatSubstation.objects.create(
            project=project,
            connected_load_kw=80,
            geom=Point(X0 + 200, Y0, srid=SRID),
        )
        return pipes

    def test_isolates_section_and_downstream(self, network):
        """Breaking B closes V1 only; V2's side has no source and loses supply too."""
        result = shutoff_simulation(network["B"])
        assert [v["name"] for v in result["valves"]] == ["S 50"]
        assert result["totals"]["pipes"] == 4  # B, C, E and D beyond V2
        assert result["totals"]["connections"] == 2
        assert result["totals"]["connected_load_kw"] == 200

    def test_closed_valve_is_a_boundary(self, project, network):
        """A normally closed valve separates without being listed."""
        HeatFitting.objects.filter(name="S 150").update(normally_open=False)
        result = shutoff_simulation(network["B"])
        assert result["totals"]["pipes"] == 3

    def test_load_balance(self, project, network):
        """Loads add up from the substations back to the plant."""
        result = load_balance(project.pk)
        load = {k: v["load_kw"] for k, v in result["pipes"].items()}
        assert load[str(network["A"].uuid)] == 200
        assert load[str(network["B"].uuid)] == 200
        assert load[str(network["C"].uuid)] == 80
        assert load[str(network["E"].uuid)] == 120
        assert result["totals"]["connected_load_kw"] == 200
        assert result["sources"][0]["load_kw"] == 200

    def test_load_endpoint(self, client, project, network):
        """The load endpoint requires a project."""
        assert client.get("/api/v1/heat/load/").status_code == 400
        data = client.get("/api/v1/heat/load/", {"project": project.pk}).json()
        assert data["totals"]["attached"] == 2

    def test_endpoint(self, client, network):
        """The endpoint wraps the simulation; unknown pipes give 404."""
        response = client.get("/api/v1/heat/shutoff/", {"pipe": str(network["D"].uuid)})
        assert response.status_code == 200
        assert [v["name"] for v in response.json()["valves"]] == ["S 150"]
        assert client.get("/api/v1/heat/shutoff/", {"pipe": "nope"}).status_code == 404


@pytest.mark.django_db
class TestExtentAndAddressLink:
    """Extent endpoint and automatic address link."""

    def test_extent(self, client, project):
        """The extent covers the project's heating features."""
        assert client.get("/api/v1/heat/extent/", {"project": project.pk}).json() == {
            "extent": None
        }
        make_pipe(project, (0, 0), (100, 0))
        extent = client.get("/api/v1/heat/extent/", {"project": project.pk}).json()[
            "extent"
        ]
        assert extent[2] > extent[0]

    def test_connection_links_nearest_address(self, client, project):
        """A connection drawn next to a building gets its address."""
        from apps.api.models import Address

        address = Address.objects.create(
            project=project,
            zip_code="24145",
            city="Kiel",
            street="Testweg",
            housenumber=1,
            flag=Flags.objects.get(id=1),
            geom=Point(X0 + 10, Y0 + 10, srid=SRID),
        )
        point = Point(X0 + 12, Y0 + 10, srid=SRID).transform(3857, clone=True)
        response = client.post(
            "/api/v1/heat/substations/",
            {
                "project": project.pk,
                "geometry": {"type": "Point", "coordinates": list(point.coords)},
            },
            format="json",
        )
        assert response.status_code == 201, response.content
        assert response.json()["address"] == str(address.uuid)
