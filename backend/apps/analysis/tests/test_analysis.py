"""Tests for the network analyses (uniform result format and key calculations)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point
from rest_framework.test import APIClient

from apps.analysis import heat, sewer, water
from apps.api.models import Flags, Projects
from apps.heat.models import HeatPipe
from apps.sewer.models import SewerManhole, SewerPipe
from apps.water.models import WaterFitting, WaterFittingType, WaterPipe

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


@pytest.fixture
def project(db):
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    return Projects.objects.create(project="Analyse-Test")


@pytest.fixture
def client(db):
    admin = get_user_model().objects.create_superuser("aadmin", "a@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


def line(*points):
    return LineString([(X0 + x, Y0 + y) for x, y in points], srid=SRID)


def test_slope_check_and_profile(project):
    """A reverse sewer is flagged; the profile follows the flow down."""
    SewerManhole.objects.create(
        project=project,
        name="S1",
        cover_level=12,
        invert_level=10,
        geom=Point(X0, Y0, srid=SRID),
    )
    SewerPipe.objects.create(
        project=project,
        name="H1",
        diameter_dn=300,
        invert_start=10,
        invert_end=9.8,
        geom=line((0, 0), (50, 0)),
    )
    SewerPipe.objects.create(
        project=project,
        name="H2",
        diameter_dn=300,
        invert_start=9.8,
        invert_end=9.9,
        geom=line((50, 0), (100, 0)),
    )
    result = sewer.slope_check(project.pk)
    findings = {r["Haltung"]: r["Befund"] for r in result["tables"][0]["rows"]}
    assert findings == {"H2": "Gegengefälle"}  # H1: 4 ‰ > 3.3 ‰

    start = Point(X0, Y0, srid=SRID)
    start.transform(3857)
    profile = sewer.profile(project.pk, x=start.x, y=start.y)
    assert [s["name"] for s in profile["profile"]["segments"]] == ["H1", "H2"]
    assert profile["profile"]["stations"][-1]["x"] == pytest.approx(100, abs=0.1)


def test_inspection_import(project):
    SewerPipe.objects.create(
        project=project, name="H1", diameter_dn=300, geom=line((0, 0), (40, 0))
    )
    report = sewer.import_inspection(
        project.pk,
        "Haltung;Station;Code;Klasse;Datum;Bemerkung\nH1;12,5;BAB;1;2027-04-15;Riss\n"
        "H1;20;BCA;3;15.04.2027;\nH9;1;X;2;;\n".encode(),
    )
    assert report["created"] == 2 and len(report["errors"]) == 1
    pipe = SewerPipe.objects.get(name="H1")
    assert pipe.condition_class == 1 and str(pipe.inspection_date) == "2027-04-15"
    plan = sewer.rehabilitation(project.pk, budget=1e9, start_year=2030)
    assert plan["tables"][0]["rows"][0]["Maßnahme"] == "Renovierung (Inliner)"


def test_heat_losses(project):
    HeatPipe.objects.create(
        project=project,
        name="FW1",
        diameter_dn=100,
        insulation_series=1,
        supply_temperature=80,
        return_temperature=50,
        geom=line((0, 0), (100, 0)),
    )
    result = heat.losses(project.pk, ground_temperature=10)
    w_per_m = result["tables"][0]["rows"][0]["W/m"]
    u = heat.u_value(100, 1)
    assert w_per_m == pytest.approx(round(u * 70 + u * 40, 1))


def test_water_fire_and_valves(client, project):
    WaterPipe.objects.create(
        project=project, name="W1", diameter_dn=150, geom=line((0, 0), (200, 0))
    )
    hydrant_type, _ = WaterFittingType.objects.get_or_create(
        fitting_type="Hydrant Unterflur"
    )
    hydrant = WaterFitting.objects.create(
        project=project,
        name="HY1",
        fitting_type=hydrant_type,
        geom=Point(X0 + 10, Y0, srid=SRID),
    )
    fire = water.fire_water(project.pk, radius=150, demand=48)
    assert fire["tables"][0]["rows"][0]["Löschwasser m³/h"] == 96

    due = water.valves(project.pk)
    assert due["tables"][0]["rows"][0]["Status"] == "nie"
    response = client.post(
        "/api/v1/analysis/water/valves/operated/",
        {"project": project.pk, "uuid": str(hydrant.pk)},
        format="json",
    )
    assert response.status_code == 200
    assert water.valves(project.pk)["tables"][0]["rows"] == []

    inp = client.get("/api/v1/analysis/water/epanet/", {"project": project.pk})
    assert inp.status_code == 200 and b"[PIPES]" in inp.content


def test_api_runs_every_analysis(client, project):
    WaterPipe.objects.create(
        project=project, name="W1", diameter_dn=100, geom=line((0, 0), (50, 0))
    )
    for utility, analyses in (
        ("sewer", sewer.ANALYSES),
        ("heat", heat.ANALYSES),
        ("water", water.ANALYSES),
    ):
        for name in analyses:
            response = client.get(
                f"/api/v1/analysis/{utility}/{name}/", {"project": project.pk}
            )
            assert response.status_code == 200, (utility, name, response.content[:200])
            assert {"features", "legend", "stats", "tables"} <= set(response.json())
    assert (
        client.get("/api/v1/analysis/sewer/nope/", {"project": project.pk}).status_code
        == 404
    )
