"""Access control, input validation and audit log of the new endpoints."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.gis.geos import LineString, Point, Polygon
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.api.models import Flags, LogEntry, Projects
from apps.coordination.models import ConstructionSite
from apps.water.models import WaterPipe

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


@pytest.fixture
def project(db):
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    project = Projects.objects.create(project="Sicherheit-Test")
    WaterPipe.objects.create(
        project=project,
        name="W1",
        geom=LineString([(X0, Y0), (X0 + 50, Y0)], srid=SRID),
    )
    return project


def client_for(role: str | None):
    """API client of a user in one of the seeded roles (or in none)."""
    cache.clear()
    user = get_user_model().objects.create_user(f"u_{role}", password="x")
    if role:
        group = Group.objects.get(name=role)
        user.groups.add(group)
    api = APIClient()
    api.force_authenticate(user)
    return api


def site_body(project):
    area = Polygon.from_bbox((X0, Y0 - 5, X0 + 50, Y0 + 5))
    area.srid = SRID
    area.transform(3857)
    return {
        "project": project.pk,
        "name": "Test",
        "utilities": ["water"],
        "start_date": "2027-01-01",
        "end_date": "2027-02-01",
        "geometry": {"type": "Polygon", "coordinates": area.coords},
    }


def test_anonymous_is_refused(project):
    api = APIClient()
    for url in (
        "/api/v1/coordination/sites/",
        "/api/v1/netinfo/export/",
        "/api/v1/water/map/",
        "/api/v1/trench-conduit-lines/",
    ):
        assert api.get(url, {"project": project.pk}).status_code in (401, 403), url


def test_user_without_role_gets_nothing(project):
    api = client_for(None)
    assert (
        api.get("/api/v1/coordination/sites/", {"project": project.pk}).status_code
        == 403
    )


def test_viewer_reads_but_cannot_change_or_export(project):
    api = client_for("Viewer")
    assert (
        api.get("/api/v1/coordination/sites/", {"project": project.pk}).status_code
        == 200
    )
    assert (
        api.post(
            "/api/v1/coordination/sites/", site_body(project), format="json"
        ).status_code
        == 403
    )
    assert (
        api.get("/api/v1/netinfo/export/", {"project": project.pk}).status_code == 403
    )


def test_editor_edits_but_cannot_delete_or_change_rules(project):
    api = client_for("Editor")
    created = api.post("/api/v1/coordination/sites/", site_body(project), format="json")
    assert created.status_code == 201
    uuid = created.json()["uuid"]
    assert api.delete(f"/api/v1/coordination/sites/{uuid}/").status_code == 403
    rule = api.get("/api/v1/coordination/rules/").json()[0]
    assert (
        api.patch(
            f"/api/v1/coordination/rules/{rule['id']}/",
            {"min_distance": 9},
            format="json",
        ).status_code
        == 403
    )
    # Editors may run the Netzauskunft; it is written to the audit log.
    export = api.get(
        "/api/v1/netinfo/export/", {"project": project.pk, "networks": "water"}
    )
    assert export.status_code == 200
    assert LogEntry.objects.filter(
        logger_name="apps.audit", message__startswith="Netzauskunft"
    ).exists()


def test_admin_deletes_with_audit(project):
    api = client_for("Admin")
    uuid = api.post(
        "/api/v1/coordination/sites/", site_body(project), format="json"
    ).json()["uuid"]
    assert api.delete(f"/api/v1/coordination/sites/{uuid}/").status_code == 204
    assert not ConstructionSite.objects.exists()
    assert LogEntry.objects.filter(
        logger_name="apps.audit", message__contains="gelöscht"
    ).exists()


def test_text_and_geometry_limits(project):
    api = client_for("Admin")
    body = site_body(project)
    assert (
        api.post(
            "/api/v1/coordination/sites/", {**body, "name": "x" * 500}, format="json"
        ).status_code
        == 400
    )
    big = Point(X0, Y0, srid=SRID).buffer(10, quadsegs=2000)
    big.transform(3857)
    assert (
        api.post(
            "/api/v1/coordination/sites/",
            {**body, "geometry": {"type": "Polygon", "coordinates": big.coords}},
            format="json",
        ).status_code
        == 400
    )
