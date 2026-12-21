"""Access control and parameter validation of the analysis endpoints."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.gis.geos import LineString, Point
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.water.models import WaterFitting, WaterFittingType, WaterPipe

SRID = 25832
X0, Y0 = 570000.0, 6015000.0
FIRE = "/api/v1/analysis/water/fire/"


@pytest.fixture
def project(db):
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    project = Projects.objects.create(project="Analyse-Sicherheit")
    WaterPipe.objects.create(
        project=project,
        name="W1",
        geom=LineString([(X0, Y0), (X0 + 50, Y0)], srid=SRID),
    )
    return project


def client_for(role: str | None):
    cache.clear()
    user = get_user_model().objects.create_user(f"a_{role}", password="x")
    if role:
        user.groups.add(Group.objects.get(name=role))
    api = APIClient()
    api.force_authenticate(user)
    return api


def test_anonymous_and_roleless_users_are_refused(project):
    assert APIClient().get(FIRE, {"project": project.pk}).status_code in (401, 403)
    assert client_for(None).get(FIRE, {"project": project.pk}).status_code == 403


def test_viewer_runs_analyses_but_cannot_export_or_change(project):
    api = client_for("Viewer")
    assert api.get(FIRE, {"project": project.pk}).status_code == 200
    assert (
        api.get("/api/v1/analysis/water/epanet/", {"project": project.pk}).status_code
        == 403
    )
    fitting = WaterFitting.objects.create(
        project=project,
        fitting_type=WaterFittingType.objects.get_or_create(fitting_type="Schieber")[0],
        geom=Point(X0, Y0, srid=SRID),
    )
    response = api.post(
        "/api/v1/analysis/water/valves/operated/",
        {"project": project.pk, "uuid": str(fitting.pk)},
        format="json",
    )
    assert response.status_code == 403


def test_analysis_parameters_are_validated(project):
    api = client_for("Admin")
    assert api.get(FIRE, {"project": project.pk, "radius": 150}).status_code == 200
    assert api.get(FIRE, {"project": project.pk, "radius": 99999}).status_code == 400
    assert api.get(FIRE, {"project": project.pk, "radius": "abc"}).status_code == 400
    assert api.get(FIRE, {"project": project.pk, "evil": 1}).status_code == 400
