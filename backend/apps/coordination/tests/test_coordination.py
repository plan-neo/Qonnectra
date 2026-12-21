"""Tests for the cross-utility coordination (co-location, collisions, sites, incidents)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point, Polygon
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.coordination import services
from apps.coordination.models import ConstructionSite, Incident
from apps.heat.models import HeatPipe
from apps.water.models import WaterPipe

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


@pytest.fixture
def project(db):
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    project = Projects.objects.create(project="Koordination-Test")
    # Water main along y=0, heat 0.5 m beside it (too close), plus a far pipe.
    WaterPipe.objects.create(
        project=project,
        name="W1",
        function="distribution",
        geom=LineString([(X0, Y0), (X0 + 100, Y0)], srid=SRID),
    )
    HeatPipe.objects.create(
        project=project,
        name="H1",
        geom=LineString([(X0 + 20, Y0 + 0.5), (X0 + 80, Y0 + 0.5)], srid=SRID),
    )
    HeatPipe.objects.create(
        project=project,
        name="H2",
        geom=LineString([(X0 + 50, Y0 - 30), (X0 + 50, Y0 + 30)], srid=SRID),
    )
    return project


@pytest.fixture
def client(db):
    admin = get_user_model().objects.create_superuser("kadmin", "k@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


def test_co_location_lengths(project):
    """60 m of the water main run within 2 m of the heat pipe H1."""
    result = services.co_location(project.pk, "water", ["heat"], 2.0)
    assert result["summary"]["reference_length"] == pytest.approx(100, abs=0.1)
    shared = result["summary"]["partners"]["heat"]["length"]
    assert 60 <= shared <= 66  # 60 m beside H1 plus a few metres at H2's crossing


def test_collisions_parallel_and_crossing(project):
    """H1 is a parallel conflict (0.5 m < 1 m), H2 only crosses."""
    result = services.collisions(project.pk)
    kinds = {
        (f["properties"]["label_b"], f["properties"]["kind"])
        for f in result["features"]
        if f["properties"]["utility_a"] == "water"
    }
    assert ("H1", "parallel") in kinds
    assert ("H2", "crossing") in kinds


def test_collision_api_returns_rules(client, project):
    response = client.get("/api/v1/coordination/collisions/", {"project": project.pk})
    assert response.status_code == 200
    assert any(r["utility_a"] == "water" for r in response.json()["rules"])


def test_sites_crud_and_overview(client, project):
    """Sites are stored from 3857 GeoJSON and overlapping ones are flagged."""
    area = Polygon.from_bbox((X0 - 5, Y0 - 5, X0 + 105, Y0 + 5))
    area.srid = SRID
    area.transform(3857)
    body = {
        "project": project.pk,
        "name": "Wasser Erneuerung",
        "utilities": ["water"],
        "start_date": "2027-03-01",
        "end_date": "2027-05-31",
        "geometry": {"type": "Polygon", "coordinates": area.coords},
    }
    first = client.post("/api/v1/coordination/sites/", body, format="json")
    assert first.status_code == 201, first.content
    second = client.post(
        "/api/v1/coordination/sites/",
        {
            **body,
            "name": "Glasfaser",
            "utilities": ["fiber"],
            "start_date": "2027-05-01",
        },
        format="json",
    )
    assert second.status_code == 201
    bad = client.post(
        "/api/v1/coordination/sites/", {**body, "end_date": "2026-01-01"}, format="json"
    )
    assert bad.status_code == 400

    overview = client.get(
        "/api/v1/coordination/sites/overview/", {"project": project.pk}
    ).json()
    first_info = next(o for o in overview if o["uuid"] == first.json()["uuid"])
    assert first_info["lengths"]["water"] == pytest.approx(100, abs=0.5)
    assert [c["name"] for c in first_info["conflicts"]] == ["Glasfaser"]
    assert ConstructionSite.objects.count() == 2


def test_incident_history(client, project):
    """Creating, commenting and resolving an incident builds its history."""
    point = Point(X0 + 10, Y0, srid=SRID)
    point.transform(3857)
    created = client.post(
        "/api/v1/coordination/incidents/",
        {
            "project": project.pk,
            "utility": "water",
            "category": "Rohrbruch",
            "priority": "high",
            "title": "Rohrbruch Hauptstraße",
            "geometry": {"type": "Point", "coordinates": point.coords},
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    uuid = created.json()["uuid"]
    url = f"/api/v1/coordination/incidents/{uuid}/events/"
    assert client.post(url, {}, format="json").status_code == 400
    client.post(
        url, {"text": "Trupp unterwegs", "status": "in_progress"}, format="json"
    )
    done = client.post(url, {"status": "resolved"}, format="json").json()
    assert done["status"] == "resolved"
    assert done["resolved_at"] is not None
    assert [e["status"] for e in done["events"]] == ["new", "in_progress", "resolved"]
    assert done["events"][1]["text"] == "Trupp unterwegs"
    assert Incident.objects.get(pk=uuid).reported_by.username == "kadmin"
