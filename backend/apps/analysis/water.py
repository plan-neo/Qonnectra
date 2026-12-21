"""Water analyses: fire water coverage, stagnation/flushing, break statistics,
valve maintenance and a simplified hydraulic calculation with EPANET export."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings
from django.db import connection

from apps.water.models import WaterFitting, WaterPipe, WaterStructure

from .common import (
    BLUE,
    GREEN,
    GREY,
    ORANGE,
    RED,
    YELLOW,
    LineGraph,
    accumulate_on_tree,
    classify,
    feature,
    fmt,
    node_key,
    result,
)

SRID = int(getattr(settings, "DEFAULT_SRID", 25832))
SOURCE_TYPES = ("pumpwerk", "wasserwerk", "hochbehälter", "behälter", "druckerhöhung")
HAZEN_C = {"gg": 100, "ggg": 130, "pe": 140, "pvc": 145, "st": 120, "az": 120}


def _query(sql: str, params: dict):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def _hazen(material: str | None) -> int:
    name = (material or "").lower()
    for key in ("ggg", "gg", "pe", "pvc", "st", "az"):
        if name.startswith(key):
            return HAZEN_C[key]
    return 120


def fire_water(project: int, radius: float = 150.0, demand: float = 48.0, **_) -> dict:
    """Hydrant coverage and the fire water each hydrant can deliver (rough DN rule)."""
    hydrants = _query(
        """
        SELECT f.uuid, COALESCE(f.name, ''), n.dn, ST_AsGeoJSON(f.geom_3857),
               ST_AsGeoJSON(ST_Transform(ST_Buffer(f.geom, %(r)s, 16), 3857))
        FROM public.water_fitting f
        JOIN public.water_fitting_type t ON t.id = f.fitting_type_id
        CROSS JOIN LATERAL (
            SELECT p.diameter_dn AS dn FROM public.water_pipe p
            WHERE p.project_id = %(p)s AND COALESCE(p.function, '') <> 'service'
            ORDER BY p.geom <-> f.geom LIMIT 1
        ) n
        WHERE f.project_id = %(p)s AND t.fitting_type ILIKE '%%hydrant%%'
        """,
        {"p": project, "r": radius},
    )
    uncovered = _query(
        """
        SELECT a.street || ' ' || a.housenumber || COALESCE(a.house_number_suffix, ''),
               ST_AsGeoJSON(a.geom_3857)
        FROM public.address a
        WHERE a.project = %(p)s AND NOT EXISTS (
            SELECT 1 FROM public.water_fitting f
            JOIN public.water_fitting_type t ON t.id = f.fitting_type_id
            WHERE f.project_id = %(p)s AND t.fitting_type ILIKE '%%hydrant%%'
              AND ST_DWithin(f.geom, a.geom, %(r)s)
        )
        """,
        {"p": project, "r": radius},
    )
    total = _query(
        "SELECT COUNT(*) FROM public.address WHERE project = %(p)s", {"p": project}
    )[0][0]

    def flow(dn):
        dn = dn or 0
        return 96 if dn >= 150 else 48 if dn >= 100 else 24

    features, rows = [], []
    for _u, name, dn, point, circle in hydrants:
        ok = flow(dn) >= demand
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(circle),
                "properties": {
                    "fill": "rgba(37,99,235,0.08)" if ok else "rgba(234,88,12,0.1)",
                    "color": BLUE if ok else ORANGE,
                    "width": 1,
                    "z": -1,
                },
            }
        )
    for _u, name, dn, point, _c in hydrants:
        ok = flow(dn) >= demand
        index = len(features)
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(point),
                "properties": {
                    "color": BLUE if ok else ORANGE,
                    "radius": 7,
                    "z": 3,
                    "label": f"{name or 'Hydrant'}: Leitung DN {dn}, ca. {flow(dn)} m³/h",
                },
            }
        )
        rows.append(
            {
                "_feature": index,
                "Hydrant": name or "–",
                "Leitung DN": dn,
                "Löschwasser m³/h": flow(dn),
                "Bedarf gedeckt": "ja" if ok else "nein",
            }
        )
    for label, point in uncovered:
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(point),
                "properties": {
                    "color": RED,
                    "radius": 3,
                    "z": 2,
                    "label": f"{label}: kein Hydrant im Umkreis",
                },
            }
        )
    covered = total - len(uncovered)
    return result(
        features,
        legend=[
            {"color": BLUE, "label": f"Hydrant, ≥ {fmt(demand)} m³/h"},
            {"color": ORANGE, "label": f"Hydrant, < {fmt(demand)} m³/h"},
            {"color": RED, "label": f"Gebäude ohne Hydrant in {fmt(radius)} m"},
        ],
        stats=[
            {"label": "Hydranten", "value": str(len(hydrants))},
            {
                "label": "Gebäude abgedeckt",
                "value": f"{covered} von {total} ({fmt(covered / total * 100 if total else 0)} %)",
            },
            {
                "label": "Hydranten unter Bedarf",
                "value": str(sum(1 for h in hydrants if flow(h[2]) < demand)),
            },
        ],
        tables=[
            {
                "title": "Hydranten",
                "columns": [
                    "Hydrant",
                    "Leitung DN",
                    "Löschwasser m³/h",
                    "Bedarf gedeckt",
                ],
                "rows": rows,
            }
        ],
    )


def _network(project: int):
    """Pipes, graph, Dijkstra tree from the sources and the demand per node (l/s)."""
    pipes = list(
        WaterPipe.objects.filter(project_id=project).select_related("material")
    )
    graph = LineGraph(pipes)
    structures = WaterStructure.objects.filter(project_id=project).select_related(
        "structure_type"
    )
    roots = [
        node_key(s.geom.x, s.geom.y)
        for s in structures
        if any(
            t in (s.structure_type.structure_type or "").lower() for t in SOURCE_TYPES
        )
    ]
    roots = [r for r in roots if r in graph.adjacency]
    if not roots:
        mains = [p for p in pipes if p.function == "transport"] or pipes
        if mains:
            biggest = max(mains, key=lambda p: (p.diameter_dn or 0, p.geom.length))
            roots = [graph.ends[biggest.pk][0]]
    dist, parent = graph.shortest_tree(roots)
    return pipes, graph, roots, dist, parent


def _demands(project: int, graph, persons: float, litres: float) -> list[tuple]:
    """(node, l/s) per house connection from residential units."""
    rows = _query(
        """
        SELECT n.uuid, ST_X(c.geom), ST_Y(c.geom),
               GREATEST((SELECT COUNT(*) FROM public.residential_unit r WHERE r.uuid_address = c.address_id), 1)
        FROM public.water_service_connection c
        CROSS JOIN LATERAL (
            SELECT p.uuid FROM public.water_pipe p WHERE p.project_id = %(p)s
            ORDER BY p.geom <-> c.geom LIMIT 1
        ) n
        WHERE c.project_id = %(p)s
        """,
        {"p": project},
    )
    by_pk = {item.pk: item for item in graph.items}
    from django.contrib.gis.geos import Point

    out = []
    for pipe_uuid, x, y, units in rows:
        pipe = by_pk.get(pipe_uuid)
        if pipe is None:
            continue
        node = graph.nearest_node_of(pipe, Point(x, y))
        out.append((node, units * persons * litres / 86400))
    return out


def stagnation(
    project: int,
    persons_per_unit: float = 2.0,
    litres_per_day: float = 130.0,
    warn_hours: float = 24.0,
    **_,
) -> dict:
    """Residence time per pipe and dead ends that should be flushed."""
    pipes, graph, roots, dist, parent = _network(project)
    demands = _demands(project, graph, persons_per_unit, litres_per_day)
    flow, _count = accumulate_on_tree(parent, demands)
    hydrants = list(
        WaterFitting.objects.filter(
            project_id=project, fitting_type__fitting_type__icontains="hydrant"
        )
    )
    features, rows = [], []
    long_pipes = 0
    for pipe in pipes:
        d = (pipe.diameter_dn or 100) / 1000
        volume = (
            math.pi * d * d / 4 * (pipe.length or pipe.geom.length) * 1000
        )  # litres
        q = flow.get(pipe.pk, 0.0)  # l/s
        hours = volume / q / 3600 if q > 0 else math.inf
        if pipe.function == "service":
            continue
        color = classify(hours, [warn_hours, warn_hours * 3], [GREEN, YELLOW, RED])
        if hours == math.inf:
            color = RED
        long_pipes += hours > warn_hours
        features.append(
            feature(
                pipe.geom_3857,
                color=color,
                width=2 + min(5, (pipe.diameter_dn or 50) / 60),
                label=f"{pipe.name or 'Leitung'} DN {pipe.diameter_dn}: Verweilzeit "
                + (
                    "unbegrenzt (kein Verbrauch)"
                    if hours == math.inf
                    else f"{fmt(hours, 1)} h"
                ),
            )
        )
    # Dead ends: nodes of non-service pipes with one connection, not a source.
    degree = defaultdict(int)
    for pipe in pipes:
        if pipe.function == "service":
            continue
        a, b = graph.ends[pipe.pk]
        degree[a] += 1
        degree[b] += 1
    dead = []
    for pipe in pipes:
        if pipe.function == "service":
            continue
        for node in graph.ends[pipe.pk]:
            if degree[node] == 1 and node not in roots:
                dead.append((pipe, node))
    for pipe, node in dead:
        d = (pipe.diameter_dn or 100) / 1000
        volume = math.pi * d * d / 4 * (pipe.length or pipe.geom.length) * 1000
        q = flow.get(pipe.pk, 0.0)
        hours = volume / q / 3600 if q > 0 else math.inf
        from django.contrib.gis.geos import Point

        p = Point(node[0] / 10, node[1] / 10, srid=pipe.geom.srid)
        hydrant = min(hydrants, key=lambda h: h.geom.distance(p), default=None)
        index = len(features)
        features.append(
            feature(
                p,
                color=RED if hours > warn_hours else ORANGE,
                radius=6,
                z=3,
                label=f"Endstrang {pipe.name or ''}",
            )
        )
        rows.append(
            {
                "_feature": index,
                "Endstrang": pipe.name or "–",
                "DN": pipe.diameter_dn,
                "Verweilzeit h": None if hours == math.inf else round(hours, 1),
                "Spülvolumen l": round(volume * 3),
                "Nächster Hydrant": (hydrant.name or "Hydrant") if hydrant else "–",
                "Entfernung m": round(hydrant.geom.distance(p)) if hydrant else None,
            }
        )
    rows.sort(
        key=lambda r: -(r["Verweilzeit h"] if r["Verweilzeit h"] is not None else 1e9)
    )
    for i, row in enumerate(rows, start=1):
        row["Reihenfolge"] = i
    return result(
        features,
        legend=[
            {"color": GREEN, "label": f"Verweilzeit < {fmt(warn_hours)} h"},
            {"color": YELLOW, "label": f"{fmt(warn_hours)}–{fmt(warn_hours * 3)} h"},
            {"color": RED, "label": f"> {fmt(warn_hours * 3)} h / Endstrang"},
        ],
        stats=[
            {"label": "Leitungen über Grenzwert", "value": str(long_pipes)},
            {"label": "Endstränge", "value": str(len(dead))},
            {
                "label": "Tagesverbrauch (geschätzt)",
                "value": f"{fmt(sum(q for _n, q in demands) * 86.4)} m³/d",
            },
        ],
        tables=[
            {
                "title": "Spülplan (Endstränge nach Verweilzeit)",
                "columns": [
                    "Reihenfolge",
                    "Endstrang",
                    "DN",
                    "Verweilzeit h",
                    "Spülvolumen l",
                    "Nächster Hydrant",
                    "Entfernung m",
                ],
                "rows": rows,
            }
        ],
    )


def breaks(project: int, match_distance: float = 15.0, **_) -> dict:
    """Break rate per material and decade and a renewal priority per pipe."""
    matched = _query(
        """
        SELECT n.uuid, i.reported_at, ST_AsGeoJSON(i.geom_3857), i.title
        FROM public.coordination_incident i
        CROSS JOIN LATERAL (
            SELECT p.uuid, p.geom FROM public.water_pipe p WHERE p.project_id = %(p)s
            ORDER BY p.geom <-> i.geom LIMIT 1
        ) n
        WHERE i.project_id = %(p)s AND i.utility = 'water'
          AND (i.category ILIKE 'Rohrbruch%%' OR i.category ILIKE 'Leckage%%')
          AND ST_DWithin(n.geom, i.geom, %(d)s)
        """,
        {"p": project, "d": match_distance},
    )
    pipes = list(
        WaterPipe.objects.filter(project_id=project).select_related("material")
    )
    per_pipe = defaultdict(int)
    years = [m[1].year for m in matched]
    span = max(1, (max(years) - min(years) + 1)) if years else 1
    for pipe_uuid, *_rest in matched:
        per_pipe[pipe_uuid] += 1

    def group(pipe):
        material = pipe.material.material if pipe.material else "unbekannt"
        decade = f"{(pipe.year // 10) * 10}er" if pipe.year else "unbekannt"
        return material, decade

    km = defaultdict(float)
    count = defaultdict(int)
    for pipe in pipes:
        if pipe.function == "service":
            continue
        g = group(pipe)
        km[g] += (pipe.length or pipe.geom.length) / 1000
        count[g] += per_pipe.get(pipe.pk, 0)
    rate = {g: count[g] / km[g] / span if km[g] else 0 for g in km}

    this_year = date.today().year
    scored = []
    for pipe in pipes:
        if pipe.function == "service":
            continue
        age = this_year - pipe.year if pipe.year else 40
        score = (
            rate.get(group(pipe), 0) * (1 + age / 50) + per_pipe.get(pipe.pk, 0) / span
        )
        scored.append((score, pipe))
    scored.sort(key=lambda s: -s[0])
    cut = scored[max(0, len(scored) // 10 - 1)][0] if scored else 0
    features, rows = [], []
    for score, pipe in scored:
        top = score >= cut and score > 0
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=RED
                if top
                else classify(score, [cut * 0.3, cut], [GREEN, YELLOW, ORANGE]),
                width=5 if top else 3,
                z=2 if top else 0,
                label=f"{pipe.name or 'Leitung'} ({group(pipe)[0]}, {pipe.year or '?'}): "
                f"{per_pipe.get(pipe.pk, 0)} Schäden, Priorität {fmt(score, 2)}",
            )
        )
        if len(rows) < 100:
            rows.append(
                {
                    "_feature": index,
                    "Leitung": pipe.name or "–",
                    "Werkstoff": group(pipe)[0],
                    "Baujahr": pipe.year,
                    "Schäden": per_pipe.get(pipe.pk, 0),
                    "Priorität": round(score, 3),
                }
            )
    for _u, _when, point, title in matched:
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(point),
                "properties": {"color": "#111827", "radius": 4, "z": 4, "label": title},
            }
        )
    class_rows = [
        {
            "Werkstoff": g[0],
            "Jahrzehnt": g[1],
            "km": round(km[g], 2),
            "Schäden": count[g],
            "Schäden/(km·a)": round(rate[g], 3),
        }
        for g in sorted(km, key=lambda g: -rate[g])
    ]
    return result(
        features,
        legend=[
            {"color": RED, "label": "Erneuerung vorrangig (oberste 10 %)"},
            {"color": ORANGE, "label": "erhöhtes Risiko"},
            {"color": YELLOW, "label": "mittleres Risiko"},
            {"color": GREEN, "label": "geringes Risiko"},
            {"color": "#111827", "label": "Rohrbruch/Leckage"},
        ],
        stats=[
            {"label": "Erfasste Schäden", "value": str(len(matched))},
            {
                "label": "Zeitraum",
                "value": f"{min(years)}–{max(years)}" if years else "–",
            },
            {
                "label": "Schadensrate gesamt",
                "value": f"{fmt(len(matched) / max(sum(km.values()), 0.001) / span, 3)} /(km·a)",
            },
        ],
        tables=[
            {
                "title": "Schadensrate nach Werkstoff und Baujahr",
                "columns": [
                    "Werkstoff",
                    "Jahrzehnt",
                    "km",
                    "Schäden",
                    "Schäden/(km·a)",
                ],
                "rows": class_rows,
            },
            {
                "title": "Erneuerungspriorität",
                "columns": ["Leitung", "Werkstoff", "Baujahr", "Schäden", "Priorität"],
                "rows": rows,
            },
        ],
    )


def valves(
    project: int,
    valve_years: float = 2.0,
    hydrant_years: float = 1.0,
    include_house: bool = False,
    **_,
) -> dict:
    """Maintenance status of valves and hydrants from their last operation."""
    today = date.today()
    features, rows = [], []
    counts = defaultdict(int)
    fittings = WaterFitting.objects.filter(project_id=project).select_related(
        "fitting_type"
    )
    for f in fittings:
        kind = (f.fitting_type.fitting_type or "").lower()
        if "hausanschluss" in kind and not include_house:
            continue
        interval = hydrant_years if "hydrant" in kind else valve_years
        if f.last_operated is None:
            state, color = "nie", GREY
            due = None
        else:
            due = f.last_operated + timedelta(days=round(interval * 365.25))
            if due < today:
                state, color = "überfällig", RED
            elif due < today + timedelta(days=90):
                state, color = "bald fällig", YELLOW
            else:
                state, color = "in Ordnung", GREEN
        counts[state] += 1
        index = len(features)
        features.append(
            feature(
                f.geom_3857,
                color=color,
                radius=6 if "hydrant" in kind else 4,
                z=2 if state in ("überfällig", "nie") else 1,
                label=f"{f.fitting_type.fitting_type} {f.name or ''}: zuletzt {f.last_operated or 'nie'}",
            )
        )
        if state != "in Ordnung":
            rows.append(
                {
                    "_feature": index,
                    "_action": str(f.pk),
                    "Armatur": f.name or "–",
                    "Art": f.fitting_type.fitting_type,
                    "Zuletzt": f.last_operated.isoformat() if f.last_operated else None,
                    "Fällig": due.isoformat() if due else "sofort",
                    "Status": state,
                }
            )
    rows.sort(key=lambda r: (r["Status"] != "überfällig", r["Fällig"]))
    return result(
        features,
        legend=[
            {"color": RED, "label": "überfällig"},
            {"color": YELLOW, "label": "in den nächsten 90 Tagen fällig"},
            {"color": GREEN, "label": "in Ordnung"},
            {"color": GREY, "label": "nie betätigt / unbekannt"},
        ],
        stats=[{"label": k, "value": str(v)} for k, v in counts.items()],
        tables=[
            {
                "title": "Fällige Armaturen",
                "columns": ["Armatur", "Art", "Zuletzt", "Fällig", "Status"],
                "rows": rows,
                "action": "operated",
                "action_label": "Betätigt",
            }
        ],
    )


def mark_operated(project: int, uuid: str) -> bool:
    """Set the last operation of a fitting to today."""
    return bool(
        WaterFitting.objects.filter(project_id=project, pk=uuid).update(
            last_operated=date.today()
        )
    )


def hydraulics(
    project: int,
    source_head: float = 50.0,
    peak_factor: float = 3.0,
    persons_per_unit: float = 2.0,
    litres_per_day: float = 130.0,
    min_pressure_bar: float = 2.0,
    **_,
) -> dict:
    """Simplified steady-state calculation on the supply tree (Hazen-Williams).

    Peak demand of the houses flows from the nearest source along the
    shortest path; loops are opened. Terrain is taken as flat, so the
    pressure is the source head minus the friction losses. For an exact
    calculation (loops, elevations, tanks) export the network to EPANET.
    """
    pipes, graph, roots, dist, parent = _network(project)
    demands = [
        (n, q * peak_factor)
        for n, q in _demands(project, graph, persons_per_unit, litres_per_day)
    ]
    flow, _count = accumulate_on_tree(parent, demands)
    by_pk = {p.pk: p for p in pipes}
    loss = {}
    for pk, q in flow.items():
        pipe = by_pk[pk]
        d = (pipe.diameter_dn or 100) / 1000
        qm3 = q / 1000
        c = _hazen(pipe.material.material if pipe.material else None)
        length = pipe.length or pipe.geom.length
        loss[pk] = (
            10.67 * length * qm3**1.852 / (c**1.852 * d**4.87) if qm3 > 0 else 0.0
        )

    head = {r: source_head for r in roots}

    def node_head(node):
        chain = []
        while node not in head and node in parent:
            chain.append(node)
            node = parent[node][1]
        base = head.get(node, source_head)
        for n in reversed(chain):
            pipe, _prev = parent[n]
            base -= loss.get(pipe.pk, 0.0)
            head[n] = base
        return head.get(chain[0], base) if chain else base

    features, rows = [], []
    low = 0
    min_bar = math.inf
    for pipe in pipes:
        a, b = graph.ends[pipe.pk]
        pressure = min(node_head(a), node_head(b)) / 10.2  # bar
        q = flow.get(pipe.pk, 0.0)
        d = (pipe.diameter_dn or 100) / 1000
        v = q / 1000 / (math.pi * d * d / 4)
        min_bar = min(min_bar, pressure)
        bad = pressure < min_pressure_bar or v > 1.5
        low += pressure < min_pressure_bar
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=classify(
                    pressure,
                    [min_pressure_bar, min_pressure_bar + 1, min_pressure_bar + 2],
                    [RED, ORANGE, YELLOW, GREEN],
                ),
                width=2 + min(5, (pipe.diameter_dn or 50) / 60),
                z=2 if bad else 0,
                label=f"{pipe.name or 'Leitung'} DN {pipe.diameter_dn}: {fmt(q, 2)} l/s, "
                f"v = {fmt(v, 2)} m/s, Druck ≈ {fmt(pressure, 2)} bar",
            )
        )
        if bad and pipe.function != "service":
            rows.append(
                {
                    "_feature": index,
                    "Leitung": pipe.name or "–",
                    "DN": pipe.diameter_dn,
                    "Durchfluss l/s": round(q, 2),
                    "v m/s": round(v, 2),
                    "Druck bar": round(pressure, 2),
                }
            )
    rows.sort(key=lambda r: r["Druck bar"])
    total = sum(q for _n, q in demands)
    return result(
        features,
        legend=[
            {"color": GREEN, "label": f"≥ {fmt(min_pressure_bar + 2, 1)} bar"},
            {
                "color": YELLOW,
                "label": f"{fmt(min_pressure_bar + 1, 1)}–{fmt(min_pressure_bar + 2, 1)} bar",
            },
            {
                "color": ORANGE,
                "label": f"{fmt(min_pressure_bar, 1)}–{fmt(min_pressure_bar + 1, 1)} bar",
            },
            {"color": RED, "label": f"< {fmt(min_pressure_bar, 1)} bar"},
        ],
        stats=[
            {"label": "Spitzenentnahme", "value": f"{fmt(total, 1)} l/s"},
            {"label": "Einspeisungen", "value": str(len(roots))},
            {
                "label": "Niedrigster Druck",
                "value": f"{fmt(min_bar, 2)} bar" if min_bar < math.inf else "–",
            },
            {
                "label": f"Leitungen unter {fmt(min_pressure_bar, 1)} bar",
                "value": str(low),
            },
            {"label": "Verfahren", "value": "Baumnäherung, ebenes Gelände"},
        ],
        tables=[
            {
                "title": "Auffällige Leitungen (Druck/Geschwindigkeit)",
                "columns": ["Leitung", "DN", "Durchfluss l/s", "v m/s", "Druck bar"],
                "rows": rows[:300],
            }
        ],
        download={"label": "EPANET-Export (.inp)", "path": "epanet"},
    )


def epanet_inp(
    project: int,
    source_head: float = 50.0,
    persons_per_unit: float = 2.0,
    litres_per_day: float = 130.0,
    **_,
) -> str:
    """The water network as EPANET input file (LPS, Hazen-Williams)."""
    pipes, graph, roots, _dist, _parent = _network(project)
    demand = defaultdict(float)
    for node, q in _demands(project, graph, persons_per_unit, litres_per_day):
        demand[node] += q
    nodes = {}
    for pipe in pipes:
        for n in graph.ends[pipe.pk]:
            nodes.setdefault(n, f"N{len(nodes) + 1}")
    root_set = set(roots)
    lines = [
        "[TITLE]",
        f"Qonnectra Wassernetz Projekt {project}",
        "",
        "[JUNCTIONS]",
        ";ID  Elev  Demand",
    ]
    for n, name in nodes.items():
        if n not in root_set:
            lines.append(f"{name}  0  {demand.get(n, 0.0):.4f}")
    lines += ["", "[RESERVOIRS]", ";ID  Head"]
    for n in roots:
        lines.append(f"{nodes[n]}  {source_head:.2f}")
    lines += [
        "",
        "[PIPES]",
        ";ID  Node1  Node2  Length  Diameter  Roughness  MinorLoss  Status",
    ]
    for i, pipe in enumerate(pipes, start=1):
        a, b = graph.ends[pipe.pk]
        if a == b:
            continue
        c = _hazen(pipe.material.material if pipe.material else None)
        lines.append(
            f"P{i}  {nodes[a]}  {nodes[b]}  {(pipe.length or pipe.geom.length):.2f}  "
            f"{pipe.diameter_dn or 100}  {c}  0  Open  ;{(pipe.name or '').replace(';', ',')}"
        )
    lines += [
        "",
        "[OPTIONS]",
        "Units  LPS",
        "Headloss  H-W",
        "",
        "[TIMES]",
        "Duration  0",
        "",
        "[COORDINATES]",
        ";Node  X  Y",
    ]
    for n, name in nodes.items():
        lines.append(f"{name}  {n[0] / 10:.2f}  {n[1] / 10:.2f}")
    lines += ["", "[END]", ""]
    return "\n".join(lines)


ANALYSES = {
    "fire": fire_water,
    "stagnation": stagnation,
    "breaks": breaks,
    "valves": valves,
    "hydraulics": hydraulics,
}
