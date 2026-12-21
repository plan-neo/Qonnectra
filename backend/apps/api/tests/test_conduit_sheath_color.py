"""Sheath colour (Mantelfarbe) of conduits in the conduit API."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.api.models import AttributesMicroductColor

from .factories import ConduitFactory


@pytest.fixture
def admin_client(db):
    admin = get_user_model().objects.create_superuser("sheath", "s@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


@pytest.mark.django_db
def test_set_list_and_clear_sheath_color(admin_client):
    red, _ = AttributesMicroductColor.objects.get_or_create(
        name_de="rot-mantel", defaults={"name_en": "red", "hex_code": "#dc2626"}
    )
    conduit = ConduitFactory()
    url = f"/api/v1/conduit/{conduit.uuid}/"

    response = admin_client.patch(url, {"sheath_color_id": red.pk}, format="json")
    assert response.status_code == 200
    assert response.json()["sheath_color"]["name_de"] == "rot-mantel"

    rows = admin_client.get(
        "/api/v1/conduit/all/", {"project": conduit.project_id}
    ).json()["results"]
    assert rows[0]["sheath_color"] == "rot-mantel"
    assert rows[0]["sheath_color_hex"] == "#dc2626"

    assert (
        admin_client.patch(url, {"sheath_color_id": None}, format="json").status_code
        == 200
    )
    conduit.refresh_from_db()
    assert conduit.sheath_color is None


@pytest.mark.django_db
def test_unknown_sheath_color_is_rejected(admin_client):
    conduit = ConduitFactory()
    response = admin_client.patch(
        f"/api/v1/conduit/{conduit.uuid}/", {"sheath_color_id": 999999}, format="json"
    )
    assert response.status_code == 400
