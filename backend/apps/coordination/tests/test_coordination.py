"""Tests for the cross-utility coordination (co-location, collisions, sites, incidents)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.coordination import services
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
