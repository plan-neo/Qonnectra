"""Tests for the network information export (Netzauskunft)."""

import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point, Polygon
from rest_framework.test import APIClient

from apps.api.models import Flags, Projects
from apps.netinfo.exporter import build_export, resolve_styles
from apps.sewer.models import SewerPipe
from apps.water.models import WaterPipe, WaterStructure, WaterStructureType

SRID = 25832
X0, Y0 = 570000.0, 6015000.0


@pytest.fixture
def project(db):
    Flags.objects.get_or_create(id=1, defaults={"flag": "Default"})
    project = Projects.objects.create(project="Auskunft-Test")
    WaterPipe.objects.create(
        project=project,
        name="VL Nord",
        geom=LineString([(X0, Y0), (X0 + 100, Y0)], srid=SRID),
    )
    WaterPipe.objects.create(
        project=project,
        name="VL Fern",
        geom=LineString([(X0 + 5000, Y0), (X0 + 5100, Y0)], srid=SRID),
    )
    stype, _ = WaterStructureType.objects.get_or_create(structure_type="Hochbehälter")
    WaterStructure.objects.create(
        project=project, structure_type=stype, geom=Point(X0, Y0, srid=SRID)
    )
    SewerPipe.objects.create(
        project=project,
        name="H 01",
        geom=LineString([(X0, Y0 + 10), (X0 + 50, Y0 + 10)], srid=SRID),
    )
    return project


@pytest.fixture
def client(db):
    admin = get_user_model().objects.create_superuser("nadmin", "n@example.com", "x")
    api = APIClient()
    api.force_authenticate(admin)
    return api


def unzip(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {name.split("/", 1)[1]: zf.read(name) for name in zf.namelist()}


def test_full_export_has_layers_styles_and_project(project):
    data, filename, counts = build_export(project, ["water", "sewer", "fiber"])
    files = unzip(data)
    assert filename.startswith("Netzauskunft_Auskunft-Test_")
    assert counts["Wasser – Leitungen"] == 2
    assert "wasser/wasser_leitungen.geojson" in files
    assert "wasser/wasser_leitungen.qml" in files
    assert "wasser/wasser.qlr" in files
    assert "abwasser/abwasser_haltungen.geojson" in files
    # no fibre features -> no fibre folder
    assert not any(name.startswith("glasfaser/") for name in files)
    gj = json.loads(files["wasser/wasser_leitungen.geojson"])
    assert gj["crs"]["properties"]["name"].endswith("25832")
    assert gj["features"][0]["properties"]["name"] in {"VL Nord", "VL Fern"}
    # all XML files are well-formed
    for name in (
        "Netzauskunft.qgs",
        "wasser/wasser.qlr",
        "wasser/wasser_leitungen.qml",
    ):
        ET.fromstring(files[name].decode().split("\n", 1)[1])
    qgs = files["Netzauskunft.qgs"].decode()
    assert "./wasser/wasser_leitungen.geojson" in qgs and "OpenStreetMap" in qgs


def test_polygon_limits_features(project):
    area = Polygon.from_bbox((X0 - 10, Y0 - 10, X0 + 200, Y0 + 50))
    area.srid = SRID
    _, _, counts = build_export(project, ["water"], area)
    assert counts["Wasser – Leitungen"] == 1
    assert counts["Wasser – Bauwerke"] == 1


def test_user_styles_are_used_and_validated():
    styles = resolve_styles(
        {
            "water": {
                "lines": {"transport": {"color": "#123456", "width": 9}},
                "points": "x",
            }
        }
    )
    assert styles["water"]["lines"]["transport"] == {"color": "#123456", "width": 9.0}
    assert styles["water"]["points"]["valve"]["color"] == "#1d4ed8"
    bad = resolve_styles({"water": {"lines": {"transport": {"color": "red"}}}})
    assert bad["water"]["lines"]["transport"]["color"] == "#1e3a8a"


def test_api_download(client, project):
    poly = Polygon.from_bbox((X0 - 10, Y0 - 10, X0 + 200, Y0 + 50))
    poly.srid = SRID
    poly.transform(3857)
    response = client.post(
        "/api/v1/netinfo/export/",
        {
            "project": project.pk,
            "networks": "water,sewer",
            "polygon": json.loads(poly.json),
        },
        format="json",
    )
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    files = unzip(response.content)
    assert "auskunftsbereich.geojson" in files
    assert "LIESMICH.txt" in files
    assert client.get("/api/v1/netinfo/export/", {"project": 99999}).status_code == 404
    bad = client.get(
        "/api/v1/netinfo/export/", {"project": project.pk, "networks": "gas"}
    )
    assert bad.status_code == 400
    full = client.get("/api/v1/netinfo/export/", {"project": project.pk})
    assert full.status_code == 200
