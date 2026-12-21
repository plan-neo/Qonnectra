"""Tests for the multi-line display endpoint (trench-conduit-lines)."""

import pytest
from django.contrib.gis.geos import LineString
from rest_framework.test import APIClient

from .factories import (
    ConduitFactory,
    ProjectFactory,
    TrenchConduitConnectionFactory,
    TrenchFactory,
)

URL = "/api/v1/trench-conduit-lines/"
# Covers the factory geometry around EPSG:25832 (0,0)-(100,0) in EPSG:3857.
WORLD = "-20037508,-20037508,20037508,20037508"


@pytest.fixture
def client(user):
    """API client of a user with the seeded viewer role (reads conduits)."""
    from django.contrib.auth.models import Group
    from django.core.cache import cache

    cache.clear()
    viewer, _ = Group.objects.get_or_create(name="Viewer")
    from apps.api.models import ModelPermission

    ModelPermission.objects.get_or_create(
        group=viewer, model_name="conduit", defaults={"access_level": "view"}
    )
    user.groups.add(viewer)
    api = APIClient()
    api.force_authenticate(user)
    return api


@pytest.mark.django_db
class TestTrenchConduitLines:
    """One feature per trench/conduit pair, with its slot in the bundle."""

    def test_requires_bbox(self, client):
        """A request without bbox is rejected."""
        assert client.get(URL).status_code == 400

    def test_requires_authentication(self):
        """Anonymous requests are refused."""
        assert APIClient().get(URL, {"bbox": WORLD}).status_code in (401, 403)

    def test_slots_per_trench(self, client):
        """Three conduits in one trench get slots 0-2 ordered by name."""
        project = ProjectFactory()
        trench = TrenchFactory(
            project=project,
            geom=LineString((500000, 6000000), (500100, 6000000), srid=25832),
        )
        for name in ("B", "C", "A"):
            TrenchConduitConnectionFactory(
                uuid_trench=trench,
                uuid_conduit=ConduitFactory(name=name, project=project),
            )

        response = client.get(URL, {"bbox": WORLD, "project": project.pk})

        assert response.status_code == 200
        props = [f["properties"] for f in response.json()["features"]]
        assert [(p["conduit_name"], p["slot"], p["slot_count"]) for p in props] == [
            ("A", 0, 3),
            ("B", 1, 3),
            ("C", 2, 3),
        ]
        assert props[0]["bundle_names"] == "A\nB\nC"

    def test_project_filter(self, client):
        """Trenches of other projects are left out."""
        other = TrenchConduitConnectionFactory()
        project = ProjectFactory()

        response = client.get(URL, {"bbox": WORLD, "project": project.pk})

        assert response.status_code == 200
        assert response.json()["features"] == []
        assert other.uuid_trench.project_id != project.pk


@pytest.mark.django_db
class TestConduitColor:
    """The conduit map colour is returned by the endpoint and validated on save."""

    def test_color_in_lines(self, client):
        """A stored colour is part of the line properties."""
        link = TrenchConduitConnectionFactory(
            uuid_conduit=ConduitFactory(color="#1f78b4")
        )
        project = link.uuid_trench.project_id

        response = client.get(URL, {"bbox": WORLD, "project": project})

        assert response.json()["features"][0]["properties"]["color"] == "#1f78b4"

    def test_patch_color(self, superuser_client):
        """A superuser can set and clear the colour; invalid values are refused."""
        conduit = ConduitFactory()
        url = f"/api/v1/conduit/{conduit.uuid}/"

        assert (
            superuser_client.patch(url, {"color": "#AABBCC"}, format="json").status_code
            == 200
        )
        conduit.refresh_from_db()
        assert conduit.color == "#AABBCC"

        assert (
            superuser_client.patch(url, {"color": "red"}, format="json").status_code
            == 400
        )
        assert (
            superuser_client.patch(url, {"color": None}, format="json").status_code
            == 200
        )
        conduit.refresh_from_db()
        assert conduit.color is None


@pytest.fixture
def superuser_client(db):
    """API client authenticated as a superuser."""
    from django.contrib.auth import get_user_model

    admin = get_user_model().objects.create_superuser("mladmin", "ml@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


@pytest.mark.django_db
class TestSheathColor:
    """The sheath colour (Mantelfarbe) is stored, served and drawn."""

    def test_sheath_color_in_lines_and_api(self, client, superuser_client):
        """A sheath colour colours the line and can be set and cleared."""
        from apps.api.models import AttributesMicroductColor

        red, _ = AttributesMicroductColor.objects.get_or_create(
            name_de="rot-test", defaults={"name_en": "red", "hex_code": "#dc2626"}
        )
        link = TrenchConduitConnectionFactory(
            uuid_conduit=ConduitFactory(color="#1f78b4")
        )
        conduit = link.uuid_conduit
        url = f"/api/v1/conduit/{conduit.uuid}/"

        response = superuser_client.patch(
            url, {"sheath_color_id": red.pk}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["sheath_color"]["hex_code"] == "#dc2626"

        lines = client.get(
            URL, {"bbox": WORLD, "project": link.uuid_trench.project_id}
        ).json()["features"]
        props = lines[0]["properties"]
        assert props["sheath_color"] == "rot-test"
        assert props["display_color"] == "#dc2626"
        assert props["color"] == "#1f78b4"

        response = superuser_client.patch(url, {"sheath_color_id": None}, format="json")
        assert response.status_code == 200
        conduit.refresh_from_db()
        assert conduit.sheath_color is None
