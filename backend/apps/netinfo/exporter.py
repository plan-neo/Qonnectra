"""Network information export (Netzauskunft) of all utility networks.

Collects the features of the chosen networks (fibre, water, sewer, district
heating) of a project, optionally only those intersecting an area, and packs
them into a ZIP:

* one folder per network with one GeoJSON file per layer
  (EPSG:25832 coordinates, all attributes, lookups as plain text),
* a QGIS style file (.qml) next to every GeoJSON and a layer definition file
  (.qlr) per network that loads its layers with styles in one go,
* a QGIS project (Netzauskunft.qgs) with all networks in groups, the
  requested area and an OpenStreetMap base map,
* a short read-me.

The layout follows Qonnectra's map styles; the colours the user set in
Einstellungen are passed in by the frontend (``styles``).
"""

from __future__ import annotations

import datetime
import io
import json
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.gdal import SpatialReference
from django.contrib.gis.geos import GEOSGeometry, LineString, MultiLineString
from django.db import models
from django.db.models import Count
from django.utils import translation

from . import qgis

NETWORKS = ("fiber", "water", "sewer", "heat")
NETWORK_TITLES = {
    "fiber": "Glasfaser",
    "water": "Wasser",
    "sewer": "Abwasser",
    "heat": "Wärme",
}
NETWORK_FOLDERS = {
    "fiber": "glasfaser",
    "water": "wasser",
    "sewer": "abwasser",
    "heat": "waerme",
}
SKIP_FIELDS = {"project", "geom", "geom_3857"}

# Default layouts, mirroring the frontend defaults (lib/map/*Styles.ts).
DEFAULT_STYLES = {
    "fiber": {"trenchColor": "#0033ff", "nodeTypeStyles": {}},
    "water": {
        "lines": {
            "transport": {"color": "#1e3a8a", "width": 6},
            "distribution": {"color": "#2563eb", "width": 4},
            "service": {"color": "#38bdf8", "width": 2.5},
        },
        "points": {
            "valve": {"color": "#1d4ed8", "size": 7},
            "houseValve": {"color": "#1d4ed8", "size": 4},
            "hydrant": {"color": "#dc2626", "size": 6},
            "otherFitting": {"color": "#64748b", "size": 6},
            "structure": {"color": "#7c3aed", "size": 10},
            "connection": {"color": "#0891b2", "size": 5},
        },
    },
    "sewer": {
        "lines": {
            "combined": {"color": "#a21caf", "width": 5},
            "foul": {"color": "#92400e", "width": 5},
            "storm": {"color": "#2563eb", "width": 5},
            "pressure": {"color": "#be123c", "width": 4},
            "connection": {"color": "#d97706", "width": 2},
        },
        "points": {
            "manhole": {"color": "#334155", "size": 6},
            "structure": {"color": "#7c3aed", "size": 10},
            "damage": {"color": "#dc2626", "size": 6},
        },
    },
    "heat": {
        "supplyColor": "#dc2626",
        "returnColor": "#2563eb",
        "lines": {
            "main": {"width": 7},
            "distribution": {"width": 4.5},
            "service": {"width": 2.5},
        },
        "points": {
            "valve": {"color": "#991b1b", "size": 7},
            "houseValve": {"color": "#991b1b", "size": 4},
            "otherFitting": {"color": "#64748b", "size": 6},
            "source": {"color": "#ea580c", "size": 12},
            "structure": {"color": "#7c3aed", "size": 9},
            "substation": {"color": "#f59e0b", "size": 5},
        },
    },
}
CONDITION_COLORS = ["#7f1d1d", "#dc2626", "#f97316", "#eab308", "#84cc16", "#16a34a"]
PALETTE = [
    "#ff6b35",
    "#e6194b",
    "#3cb44b",
    "#4363d8",
    "#f58231",
    "#911eb4",
    "#46f0f0",
    "#f032e6",
    "#9a6324",
    "#008080",
]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


# ------------------------------------------------------------------ helpers
def _merge(default, given):
    """Deep-merge user styles over the defaults, keeping only sane values."""
    if isinstance(default, dict):
        out = dict(default)
        if isinstance(given, dict):
            for key, value in given.items():
                out[key] = _merge(default.get(key), value) if key in default else value
        return out
    if isinstance(default, str) and isinstance(given, str) and HEX.match(given):
        return given
    if isinstance(default, (int, float)) and isinstance(given, (int, float)):
        return float(given)
    return default


def resolve_styles(given: dict | None) -> dict:
    """Layouts of all networks: the user's settings over the defaults."""
    given = given if isinstance(given, dict) else {}
    styles = {
        key: _merge(value, given.get(key)) for key, value in DEFAULT_STYLES.items()
    }
    node_styles = (
        given.get("fiber", {}).get("nodeTypeStyles")
        if isinstance(given.get("fiber"), dict)
        else None
    )
    styles["fiber"]["nodeTypeStyles"] = (
        node_styles if isinstance(node_styles, dict) else {}
    )
    return styles


def mm(px: float) -> float:
    """Screen pixels to millimetres for QGIS."""
    return round(float(px) * qgis.PX_TO_MM, 3)


def line(color, width_px, dash=None, color_field=None):
    layer = {"color": color, "width": mm(width_px)}
    if dash:
        layer["dash"] = dash
    if color_field:
        layer["color_field"] = color_field
    return {"kind": "line", "layers": [layer]}


def marker(color, size_px, shape="circle", outline="#ffffff", outline_width=0.3):
    return {
        "kind": "marker",
        "shape": shape,
        "color": color,
        "size": mm(size_px * 2),
        "outline": outline,
        "outline_width": outline_width,
    }


def fill(color, alpha=0.12, dash=False):
    return {
        "kind": "fill",
        "color": color,
        "alpha": alpha,
        "outline": color,
        "outline_width": 0.6,
        "dash": dash,
    }


def _jsonable(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return str(value)


def _round(coords):
    if isinstance(coords, (int, float)):
        return round(coords, 3)
    return [_round(c) for c in coords]


def geometry_json(geom: GEOSGeometry) -> dict:
    """GeoJSON geometry in the stored SRID, coordinates to the millimetre."""
    data = json.loads(geom.json)
    data["coordinates"] = _round(data["coordinates"])
    return data


@dataclass
class Layer:
    """One exported layer: features, look and readable field names."""

    network: str
    key: str
    title: str
    geometry: str  # point / line / polygon
    renderer: dict
    label: dict | None = None
    features: list = field(default_factory=list)
    aliases: dict = field(default_factory=dict)

    @property
    def file(self) -> str:
        return f"{NETWORK_FOLDERS.get(self.network, self.network)}_{self.key}.geojson"


def model_features(queryset, extra=None):
    """Features and field aliases of a queryset: all fields, lookups as text."""
    model = queryset.model
    fields = [
        f
        for f in model._meta.concrete_fields
        if f.name not in SKIP_FIELDS
        and not isinstance(f, (GeometryField, models.GeneratedField))
    ]
    related = [f.name for f in fields if f.is_relation]
    with translation.override("de"):
        aliases = {f.name: str(f.verbose_name) for f in fields}
    features = []
    for obj in queryset.select_related(*related).iterator(chunk_size=2000):
        if obj.geom is None or obj.geom.empty:
            continue
        props = {}
        for f in fields:
            value = getattr(obj, f.name)
            props[f.name] = (
                str(value) if f.is_relation and value is not None else _jsonable(value)
            )
        if extra:
            props.update(extra(obj))
        features.append((obj.geom, props))
    return features, aliases


def _in_area(queryset, area):
    return queryset.filter(geom__intersects=area) if area is not None else queryset


# ------------------------------------------------------------------- fibre
def fiber_layers(project_id: int, area, styles: dict) -> list[Layer]:
    """Trenches, nodes, conduits, cables, addresses and areas."""
    from apps.api.models import (
        Address,
        Area,
        AttributesNodeType,
        Cable,
        Conduit,
        Node,
        ResidentialUnit,
        Trench,
        TrenchConduitConnection,
    )
    from apps.api.routing import find_path_through_trenches

    st = styles["fiber"]
    layers = []

    trench = Layer(
        "fiber",
        "trassen",
        "Trassen",
        "line",
        {
            "type": "categorized",
            "attr": "CASE WHEN \"house_connection\" THEN 'Hausanschlusstrasse' ELSE 'Trasse' END",
            "categories": [
                ("Trasse", "Trasse", line(st["trenchColor"], 6)),
                (
                    "Hausanschlusstrasse",
                    "Hausanschlusstrasse",
                    line(st["trenchColor"], 3.5),
                ),
            ],
            "default": line(st["trenchColor"], 5),
        },
        {"field": "id_trench", "max_scale": 800},
    )
    trench.features, trench.aliases = model_features(
        _in_area(Trench.objects.filter(project_id=project_id), area)
    )
    layers.append(trench)

    node_types = list(AttributesNodeType.objects.order_by("node_type"))
    node_cats = []
    for i, nt in enumerate(node_types):
        cfg = st["nodeTypeStyles"].get(nt.node_type) or {}
        color = (
            cfg.get("color")
            if HEX.match(str(cfg.get("color", "")))
            else PALETTE[i % len(PALETTE)]
        )
        size = cfg.get("size") if isinstance(cfg.get("size"), (int, float)) else 5
        shape = "square" if cfg.get("shape") == "square" else "circle"
        node_cats.append(
            (nt.node_type, nt.node_type, marker(color, size, shape, "#1f2937"))
        )
    nodes = Layer(
        "fiber",
        "knoten",
        "Knoten",
        "point",
        {
            "type": "categorized",
            "attr": "node_type",
            "categories": node_cats,
            "default": marker("#ff6b35", 5),
        },
        {"field": "name", "max_scale": 1500},
    )
    nodes.features, nodes.aliases = model_features(
        _in_area(Node.objects.filter(project_id=project_id), area)
    )
    layers.append(nodes)

    # Conduits and cables run in trenches: their line is the union of those trenches.
    trench_geom = {
        t.uuid: t.geom
        for t in Trench.objects.filter(project_id=project_id).only("uuid", "geom")
    }
    conduit_trenches: dict = {}
    for c_id, t_id in TrenchConduitConnection.objects.filter(
        uuid_conduit__project_id=project_id
    ).values_list("uuid_conduit_id", "uuid_trench_id"):
        conduit_trenches.setdefault(c_id, []).append(t_id)

    def merged(trench_ids):
        lines = [trench_geom[t] for t in trench_ids if t in trench_geom]
        if not lines:
            return None
        multi = MultiLineString(lines, srid=lines[0].srid)
        result = multi.merged
        return result if isinstance(result, (LineString, MultiLineString)) else multi

    conduit_layer = Layer(
        "fiber",
        "rohrverbaende",
        "Rohrverbände",
        "line",
        {"type": "single", "symbol": line("#808080", 2.2, color_field="color")},
        {"field": "name", "max_scale": 1000},
    )
    feats, conduit_layer.aliases = model_features(
        _ConduitProxy(
            Conduit.objects.filter(project_id=project_id), conduit_trenches, merged
        ),
        extra=lambda obj: {
            "mikrorohre": obj.n_microducts,
            "trassen": len(conduit_trenches.get(obj.uuid, [])),
        },
    )
    conduit_layer.features = [f for f in feats if area is None or f[0].intersects(area)]
    conduit_layer.aliases.update(
        {"mikrorohre": "Mikrorohre", "trassen": "Anzahl Trassen"}
    )
    layers.append(conduit_layer)

    cable_layer = Layer(
        "fiber",
        "kabel",
        "Kabel",
        "line",
        {"type": "single", "symbol": line("#111827", 1.2, dash=[2.5, 1.2])},
        {"field": "name", "max_scale": 1000},
    )

    def cable_route(cable):
        from apps.api.routing import get_cable_connected_trenches_with_geometry

        trenches = get_cable_connected_trenches_with_geometry(cable.pk)
        ids = [uuid.UUID(t["id"]) for t in trenches]
        start, end = cable.uuid_node_start, cable.uuid_node_end
        if start is not None and end is not None and trenches:
            path, _ = find_path_through_trenches(
                trenches, (start.geom.x, start.geom.y), (end.geom.x, end.geom.y)
            ) or (None, None)
            if path:
                ids = [uuid.UUID(t) for t in path]
        return merged(ids)

    feats, cable_layer.aliases = model_features(
        _CableProxy(Cable.objects.filter(project_id=project_id), cable_route),
        extra=lambda obj: {"fasern": getattr(obj.cable_type, "fiber_count", None)},
    )
    cable_layer.features = [f for f in feats if area is None or f[0].intersects(area)]
    cable_layer.aliases["fasern"] = "Faseranzahl"
    layers.append(cable_layer)

    units = dict(
        ResidentialUnit.objects.filter(uuid_address__project_id=project_id)
        .values("uuid_address")
        .annotate(n=Count("uuid"))
        .values_list("uuid_address", "n")
    )
    addresses = Layer(
        "fiber",
        "adressen",
        "Adressen",
        "point",
        {"type": "single", "symbol": marker("#949494", 3, outline="#ffffff")},
        {"field": "anschrift", "max_scale": 1000, "size": 6},
    )
    addresses.features, addresses.aliases = model_features(
        _in_area(Address.objects.filter(project_id=project_id), area),
        extra=lambda a: {
            "anschrift": f"{a.street} {a.housenumber}{a.house_number_suffix or ''}",
            "wohneinheiten": units.get(a.uuid, 0),
        },
    )
    addresses.aliases.update(
        {"anschrift": "Anschrift", "wohneinheiten": "Wohneinheiten"}
    )
    layers.append(addresses)

    area_colors = ["#22c55e", "#0ea5e9", "#a855f7", "#f97316", "#64748b"]
    area_types = sorted(
        {
            str(a)
            for a in Area.objects.filter(project_id=project_id).values_list(
                "area_type__area_type", flat=True
            )
        }
    )
    areas = Layer(
        "fiber",
        "gebiete",
        "Gebiete",
        "polygon",
        {
            "type": "categorized",
            "attr": "area_type",
            "categories": [
                (t, t, fill(area_colors[i % len(area_colors)], 0.08 if i else 0.04))
                for i, t in enumerate(area_types)
            ],
            "default": fill("#22c55e"),
        },
        {"field": "name", "max_scale": 4000},
    )
    areas.features, areas.aliases = model_features(
        _in_area(Area.objects.filter(project_id=project_id), area)
    )
    layers.append(areas)
    # Layer tree order (top first): points above lines, conduits above trenches.
    order = ["knoten", "adressen", "kabel", "rohrverbaende", "trassen", "gebiete"]
    return sorted(layers, key=lambda layer: order.index(layer.key))


class _GeomProxy:
    """Queryset wrapper that gives every object a computed ``geom`` (conduits, cables)."""

    def __init__(self, queryset, compute):
        self._qs = queryset
        self._compute = compute
        self.model = queryset.model

    def select_related(self, *names):
        return _GeomProxy(self._qs.select_related(*names), self._compute)

    def annotate(self, **kwargs):
        return _GeomProxy(self._qs.annotate(**kwargs), self._compute)

    def iterator(self, chunk_size=2000):
        for obj in self._qs.iterator(chunk_size=chunk_size):
            obj.geom = self._compute(obj)
            yield obj


def _ConduitProxy(queryset, conduit_trenches, merged):  # noqa: N802
    qs = queryset.annotate(n_microducts=Count("microduct", distinct=True))
    return _GeomProxy(qs, lambda c: merged(conduit_trenches.get(c.uuid, [])))


def _CableProxy(queryset, route):  # noqa: N802
    return _GeomProxy(
        queryset.select_related("uuid_node_start", "uuid_node_end", "cable_type"), route
    )


# --------------------------------------------------------------- utilities
def water_layers(project_id: int, area, styles: dict) -> list[Layer]:
    """Pipes, fittings, structures and service connections."""
    from apps.water.models import (
        WaterFitting,
        WaterFittingType,
        WaterPipe,
        WaterServiceConnection,
        WaterStructure,
    )

    st = styles["water"]
    lines_, points = st["lines"], st["points"]
    pipes = Layer(
        "water",
        "leitungen",
        "Leitungen",
        "line",
        {
            "type": "categorized",
            "attr": "function",
            "categories": [
                (key, label, line(lines_[key]["color"], lines_[key]["width"]))
                for key, label in (
                    ("transport", "Transportleitung"),
                    ("distribution", "Versorgungsleitung"),
                    ("service", "Hausanschlussleitung"),
                )
            ],
            "default": line("#2563eb", 3),
        },
        {"field": "name", "max_scale": 1500},
    )
    pipes.features, pipes.aliases = model_features(
        _in_area(WaterPipe.objects.filter(project_id=project_id), area)
    )

    def fitting_symbol(ft):
        if ft.fitting_type == "Hausanschlussschieber":
            p = points["houseValve"]
            return marker("#ffffff", p["size"], "diamond", p["color"], 0.5)
        if ft.is_valve:
            p = points["valve"]
            return marker("#ffffff", p["size"], "diamond", p["color"], 0.6)
        if ft.fitting_type.startswith("Hydrant"):
            return marker(points["hydrant"]["color"], points["hydrant"]["size"])
        return marker(
            points["otherFitting"]["color"], points["otherFitting"]["size"], "triangle"
        )

    fittings = Layer(
        "water",
        "armaturen",
        "Armaturen",
        "point",
        {
            "type": "categorized",
            "attr": "fitting_type",
            "categories": [
                (ft.fitting_type, ft.fitting_type, fitting_symbol(ft))
                for ft in WaterFittingType.objects.order_by("fitting_type")
            ],
            "default": marker(points["otherFitting"]["color"], 5, "triangle"),
        },
        {"field": "name", "max_scale": 800},
    )
    fittings.features, fittings.aliases = model_features(
        _in_area(WaterFitting.objects.filter(project_id=project_id), area)
    )
    structures = Layer(
        "water",
        "bauwerke",
        "Bauwerke",
        "point",
        {
            "type": "single",
            "symbol": marker(
                points["structure"]["color"], points["structure"]["size"], "diamond"
            ),
        },
        {"field": "name", "max_scale": 5000},
    )
    structures.features, structures.aliases = model_features(
        _in_area(WaterStructure.objects.filter(project_id=project_id), area)
    )
    connections = Layer(
        "water",
        "hausanschluesse",
        "Hausanschlüsse",
        "point",
        {
            "type": "single",
            "symbol": marker(
                points["connection"]["color"], points["connection"]["size"]
            ),
        },
        {"field": "meter_number", "max_scale": 800},
    )
    connections.features, connections.aliases = model_features(
        _in_area(WaterServiceConnection.objects.filter(project_id=project_id), area)
    )
    return [structures, fittings, connections, pipes]


def sewer_layers(project_id: int, area, styles: dict) -> list[Layer]:
    """Sewers, manholes, house connections, structures and damages."""
    from apps.sewer.models import (
        SewerDamage,
        SewerManhole,
        SewerPipe,
        SewerServiceConnection,
        SewerStructure,
    )

    st = styles["sewer"]
    lines_, points = st["lines"], st["points"]
    pipes = Layer(
        "sewer",
        "haltungen",
        "Haltungen",
        "line",
        {
            "type": "categorized",
            "attr": "CASE WHEN \"pipe_type\" = 'pressure' THEN 'pressure' ELSE \"system\" END",
            "categories": [
                (
                    "combined",
                    "Mischwasser",
                    line(lines_["combined"]["color"], lines_["combined"]["width"]),
                ),
                (
                    "foul",
                    "Schmutzwasser",
                    line(lines_["foul"]["color"], lines_["foul"]["width"]),
                ),
                (
                    "storm",
                    "Regenwasser",
                    line(lines_["storm"]["color"], lines_["storm"]["width"]),
                ),
                (
                    "pressure",
                    "Druckleitung",
                    line(
                        lines_["pressure"]["color"],
                        lines_["pressure"]["width"],
                        dash=[3, 1, 0.5, 1],
                    ),
                ),
            ],
            "default": line("#a21caf", 4),
        },
        {"field": "name", "max_scale": 1500},
    )
    pipes.features, pipes.aliases = model_features(
        _in_area(SewerPipe.objects.filter(project_id=project_id), area)
    )
    manholes = Layer(
        "sewer",
        "schaechte",
        "Schächte",
        "point",
        {
            "type": "single",
            "symbol": marker(
                "#ffffff",
                points["manhole"]["size"],
                "circle",
                points["manhole"]["color"],
                0.7,
            ),
        },
        {"field": "name", "max_scale": 800},
    )
    manholes.features, manholes.aliases = model_features(
        _in_area(SewerManhole.objects.filter(project_id=project_id), area)
    )
    connections = Layer(
        "sewer",
        "hausanschluesse",
        "Hausanschlüsse",
        "line",
        {
            "type": "single",
            "symbol": line(
                lines_["connection"]["color"], lines_["connection"]["width"]
            ),
        },
    )
    connections.features, connections.aliases = model_features(
        _in_area(SewerServiceConnection.objects.filter(project_id=project_id), area)
    )
    structures = Layer(
        "sewer",
        "sonderbauwerke",
        "Sonderbauwerke",
        "point",
        {
            "type": "single",
            "symbol": marker(
                points["structure"]["color"], points["structure"]["size"], "diamond"
            ),
        },
        {"field": "name", "max_scale": 5000},
    )
    structures.features, structures.aliases = model_features(
        _in_area(SewerStructure.objects.filter(project_id=project_id), area)
    )
    damages = Layer(
        "sewer",
        "schaeden",
        "Schäden",
        "point",
        {
            "type": "categorized",
            "attr": 'to_string("condition_class")',
            "categories": [
                (
                    str(i),
                    f"Zustandsklasse {i}",
                    marker(CONDITION_COLORS[i], points["damage"]["size"], "square"),
                )
                for i in range(6)
            ],
            "default": marker("#94a3b8", points["damage"]["size"], "square"),
        },
        {"field": "code", "max_scale": 600},
    )
    damages.features, damages.aliases = model_features(
        _in_area(SewerDamage.objects.filter(project_id=project_id), area)
    )
    return [structures, damages, manholes, pipes, connections]


def heat_layers(project_id: int, area, styles: dict) -> list[Layer]:
    """Heating pipes, fittings, plants/structures and substations."""
    from apps.heat.models import (
        HeatFitting,
        HeatFittingType,
        HeatPipe,
        HeatStructure,
        HeatStructureType,
        HeatSubstation,
    )

    st = styles["heat"]
    points = st["points"]

    def pair(width_px):
        return {
            "kind": "line",
            "layers": [
                {"color": st["returnColor"], "width": mm(width_px)},
                {"color": st["supplyColor"], "width": mm(max(1, width_px * 0.45))},
            ],
        }

    pipes = Layer(
        "heat",
        "leitungen",
        "Leitungen (Vor-/Rücklauf)",
        "line",
        {
            "type": "categorized",
            "attr": "level",
            "categories": [
                (key, label, pair(st["lines"][key]["width"]))
                for key, label in (
                    ("main", "Hauptleitung"),
                    ("distribution", "Verteilleitung"),
                    ("service", "Hausanschlussleitung"),
                )
            ],
            "default": pair(4),
        },
        {"field": "name", "max_scale": 1500},
    )
    pipes.features, pipes.aliases = model_features(
        _in_area(HeatPipe.objects.filter(project_id=project_id), area)
    )

    def fitting_symbol(ft):
        if ft.fitting_type == "Hausanschlussarmatur":
            p = points["houseValve"]
            return marker("#ffffff", p["size"], "diamond", p["color"], 0.5)
        if ft.is_valve:
            p = points["valve"]
            return marker("#ffffff", p["size"], "diamond", p["color"], 0.6)
        return marker(
            points["otherFitting"]["color"], points["otherFitting"]["size"], "triangle"
        )

    fittings = Layer(
        "heat",
        "armaturen",
        "Armaturen",
        "point",
        {
            "type": "categorized",
            "attr": "fitting_type",
            "categories": [
                (ft.fitting_type, ft.fitting_type, fitting_symbol(ft))
                for ft in HeatFittingType.objects.order_by("fitting_type")
            ],
            "default": marker(points["otherFitting"]["color"], 5, "triangle"),
        },
        {"field": "name", "max_scale": 800},
    )
    fittings.features, fittings.aliases = model_features(
        _in_area(HeatFitting.objects.filter(project_id=project_id), area)
    )
    structures = Layer(
        "heat",
        "erzeuger_bauwerke",
        "Erzeuger & Bauwerke",
        "point",
        {
            "type": "categorized",
            "attr": "structure_type",
            "categories": [
                (
                    t.structure_type,
                    t.structure_type,
                    marker(points["source"]["color"], points["source"]["size"])
                    if t.is_source
                    else marker(
                        points["structure"]["color"],
                        points["structure"]["size"],
                        "diamond",
                    ),
                )
                for t in HeatStructureType.objects.order_by("structure_type")
            ],
            "default": marker(points["structure"]["color"], 8, "diamond"),
        },
        {"field": "name", "max_scale": 5000},
    )
    structures.features, structures.aliases = model_features(
        _in_area(HeatStructure.objects.filter(project_id=project_id), area)
    )
    substations = Layer(
        "heat",
        "uebergabestationen",
        "Hausübergabestationen",
        "point",
        {
            "type": "single",
            "symbol": marker(
                points["substation"]["color"],
                points["substation"]["size"],
                "diamond",
                "#7c2d12",
            ),
        },
        {"field": "connected_load_kw", "max_scale": 800},
    )
    substations.features, substations.aliases = model_features(
        _in_area(HeatSubstation.objects.filter(project_id=project_id), area)
    )
    return [structures, fittings, substations, pipes]


BUILDERS = {
    "fiber": fiber_layers,
    "water": water_layers,
    "sewer": sewer_layers,
    "heat": heat_layers,
}


# ------------------------------------------------------------------- export
def _feature_collection(layer: Layer, srid: int) -> str:
    return json.dumps(
        {
            "type": "FeatureCollection",
            "name": layer.file[:-8],
            "crs": {
                "type": "name",
                "properties": {"name": f"urn:ogc:def:crs:EPSG::{srid}"},
            },
            "features": [
                {
                    "type": "Feature",
                    "geometry": geometry_json(geom),
                    "properties": props,
                }
                for geom, props in layer.features
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _slug(text: str) -> str:
    text = (
        text.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("Ä", "Ae")
        .replace("Ö", "Oe")
        .replace("Ü", "Ue")
        .replace("ß", "ss")
    )
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "Projekt"


def build_export(project, networks, area=None, styles=None) -> tuple[bytes, str, dict]:
    """Build the Netzauskunft ZIP.

    Args:
        project: The project.
        networks: Iterable of ``fiber``, ``water``, ``sewer``, ``heat``.
        area: Polygon in the project SRID to limit the export, or None.
        styles: The user's map layouts (``{"water": {...}, ...}``).

    Returns:
        tuple: ZIP bytes, file name and feature counts per layer.
    """
    srid = int(settings.DEFAULT_SRID)
    sref = SpatialReference(srid)
    srs = qgis.srs_xml(srid, sref.wkt, sref.proj4, sref.name)
    resolved = resolve_styles(styles)
    today = datetime.date.today()
    base = f"Netzauskunft_{_slug(project.project)}_{today.isoformat()}"

    groups: list[tuple[str, list[dict]]] = []
    counts: dict[str, int] = {}
    extent = list(area.extent) if area is not None else None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for network in [n for n in NETWORKS if n in set(networks)]:
            folder = NETWORK_FOLDERS[network]
            layers = [
                layer
                for layer in BUILDERS[network](project.pk, area, resolved)
                if layer.features
            ]
            specs = []
            for layer in layers:
                spec = {
                    "id": f"{folder}_{layer.key}_{uuid.uuid4().hex[:8]}",
                    "title": layer.title,
                    "file": layer.file,
                    "path": f"./{folder}/{layer.file}",
                    "geometry": layer.geometry,
                    "renderer": layer.renderer,
                    "label": layer.label,
                    "aliases": layer.aliases,
                }
                specs.append(spec)
                zf.writestr(
                    f"{base}/{folder}/{layer.file}", _feature_collection(layer, srid)
                )
                zf.writestr(f"{base}/{folder}/{layer.file[:-8]}.qml", qgis.qml(spec))
                counts[f"{NETWORK_TITLES[network]} – {layer.title}"] = len(
                    layer.features
                )
                if area is None:
                    for geom, _ in layer.features:
                        x0, y0, x1, y1 = geom.extent
                        if extent is None:
                            extent = [x0, y0, x1, y1]
                        else:
                            extent = [
                                min(extent[0], x0),
                                min(extent[1], y0),
                                max(extent[2], x1),
                                max(extent[3], y1),
                            ]
            if specs:
                zf.writestr(
                    f"{base}/{folder}/{folder}.qlr",
                    qgis.qlr(NETWORK_TITLES[network], specs, srs),
                )
                groups.append((NETWORK_TITLES[network], specs))

        top = []
        if area is not None:
            area_spec = {
                "id": f"auskunftsbereich_{uuid.uuid4().hex[:8]}",
                "title": "Auskunftsbereich",
                "file": "auskunftsbereich.geojson",
                "path": "./auskunftsbereich.geojson",
                "geometry": "polygon",
                "renderer": {"type": "single", "symbol": fill("#dc2626", 0, dash=True)},
                "label": None,
                "aliases": {},
            }
            zf.writestr(
                f"{base}/auskunftsbereich.geojson",
                json.dumps(
                    {
                        "type": "FeatureCollection",
                        "name": "auskunftsbereich",
                        "crs": {
                            "type": "name",
                            "properties": {"name": f"urn:ogc:def:crs:EPSG::{srid}"},
                        },
                        "features": [
                            {
                                "type": "Feature",
                                "geometry": geometry_json(area),
                                "properties": {
                                    "projekt": project.project,
                                    "datum": today.isoformat(),
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
            )
            zf.writestr(f"{base}/auskunftsbereich.qml", qgis.qml(area_spec))
            top.append(area_spec)

        zf.writestr(
            f"{base}/Netzauskunft.qgs",
            qgis.qgs(
                f"Netzauskunft {project.project}",
                groups,
                tuple(extent) if extent else None,
                srs,
                top,
            ),
        )
        zf.writestr(
            f"{base}/LIESMICH.txt",
            _readme(
                project,
                networks,
                area,
                counts,
                srid,
                today,
                _asbestos_length(project, area) if "water" in set(networks) else 0.0,
            ),
        )
    return buf.getvalue(), f"{base}.zip", counts


def _asbestos_length(project, area) -> float:
    """Length of asbestos cement water pipes (in the area), in metres."""
    from django.db.models import Q

    from apps.water.models import WaterPipe

    pipes = WaterPipe.objects.filter(project=project).filter(
        Q(material__material__icontains="asbest")
        | Q(material__material__istartswith="AZ")
    )
    if area is not None:
        pipes = pipes.filter(geom__intersects=area)
    return sum(p.length or p.geom.length for p in pipes)


ASBESTOS_WARNING = [
    "",
    "!!! WARNHINWEIS ASBESTZEMENT !!!",
    "------------------------------",
    "Im Auskunftsbereich liegen Wasserleitungen aus Asbestzement (AZ), zusammen ca. {length} m.",
    "Arbeiten an AZ-Rohren nur durch sachkundiges Personal nach TRGS 519 (Asbest:",
    "Abbruch-, Sanierungs- oder Instandhaltungsarbeiten): keine spanende oder",
    "schleifende Bearbeitung, Staubentwicklung vermeiden, Abfälle als gefährlichen",
    "Abfall entsorgen. Vor Beginn der Arbeiten den Netzbetreiber informieren.",
]


def _readme(project, networks, area, counts, srid, today, asbestos=0.0) -> str:
    lines = [
        f"Netzauskunft – {project.project}",
        f"Erstellt am {today.strftime('%d.%m.%Y')} mit Qonnectra",
        "",
        "Bereich: "
        + (
            "gezeichnetes Polygon (auskunftsbereich.geojson)"
            if area is not None
            else "Komplettnetz"
        ),
        "Netze: "
        + ", ".join(NETWORK_TITLES[n] for n in NETWORKS if n in set(networks)),
        f"Koordinatensystem: EPSG:{srid} (ETRS89 / UTM Zone 32N)",
        "",
        "Inhalt",
        "------",
        "Netzauskunft.qgs   QGIS-Projekt mit allen Netzen, Layout und OpenStreetMap-Hintergrund",
        "<netz>/*.geojson   Daten je Ebene (eine Datei pro Ebene)",
        "<netz>/*.qml       QGIS-Stil je Ebene (wird beim Laden der GeoJSON-Datei automatisch",
        "                   verwendet, wenn er daneben liegt)",
        "<netz>/<netz>.qlr  QGIS-Layerdatei: lädt alle Ebenen eines Netzes mit Layout",
        "                   (QGIS: Layer > Layerdefinitionsdatei hinzufügen)",
        "",
        "Hinweis: Im Polygon-Modus sind alle Objekte enthalten, die den Bereich berühren;",
        "Leitungen werden nicht abgeschnitten.",
        "",
        "Objekte",
        "-------",
    ]
    lines += [f"{name}: {count}" for name, count in counts.items()] or [
        "(keine Objekte im Bereich)"
    ]
    if asbestos > 0:
        lines += [
            line.format(length=f"{asbestos:,.0f}".replace(",", "."))
            for line in ASBESTOS_WARNING
        ]
    return "\r\n".join(lines) + "\r\n"
