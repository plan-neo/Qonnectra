"""District heating analyses: densification potential, heat density, heat losses
and hydraulic balancing."""

from __future__ import annotations

import math
from collections import defaultdict

from django.conf import settings
from django.contrib.gis.geos import Polygon
from django.db import connection

from apps.heat.models import HeatPipe, HeatStructure, HeatSubstation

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
CONNECTION_TOLERANCE = 2.0


def _addresses_with_units(project: int):
    sql = """
        SELECT a.uuid, a.street, a.housenumber, COALESCE(a.house_number_suffix, ''),
               ST_X(a.geom), ST_Y(a.geom),
               (SELECT COUNT(*) FROM public.residential_unit r WHERE r.uuid_address = a.uuid)
        FROM public.address a WHERE a.project = %(p)s
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"p": project})
        return cursor.fetchall()


def densification(
    project: int, distance: float = 30.0, kw_per_unit: float = 8.0, **_
) -> dict:
    """Buildings near the heat network without a substation, with estimated load."""
    sql = """
        SELECT a.uuid, a.street || ' ' || a.housenumber || COALESCE(a.house_number_suffix, ''),
               (SELECT COUNT(*) FROM public.residential_unit r WHERE r.uuid_address = a.uuid),
               near.d, ST_AsGeoJSON(ST_Transform(a.geom, 3857)),
               ST_AsGeoJSON(ST_Transform(ST_ShortestLine(a.geom, near.geom), 3857))
        FROM public.address a
        CROSS JOIN LATERAL (
            SELECT p.geom, ST_Distance(p.geom, a.geom) AS d FROM public.heat_pipe p
            WHERE p.project_id = %(p)s ORDER BY p.geom <-> a.geom LIMIT 1
        ) near
        WHERE a.project = %(p)s AND near.d <= %(d)s
          AND NOT EXISTS (
              SELECT 1 FROM public.heat_substation s
              WHERE s.project_id = %(p)s
                AND (s.address_id = a.uuid OR ST_DWithin(s.geom, a.geom, 15))
          )
        ORDER BY near.d
    """
    import json

    with connection.cursor() as cursor:
        cursor.execute(sql, {"p": project, "d": distance})
        found = cursor.fetchall()
    features, rows = [], []
    total_kw = total_len = 0.0
    for _uuid, label, units, d, point, line in found:
        kw = max(units, 1) * kw_per_unit
        total_kw += kw
        total_len += d
        color = classify(d, [10, 20], [GREEN, YELLOW, ORANGE])
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(line),
                "properties": {"color": color, "width": 2, "z": 1},
            }
        )
        index = len(features)
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(point),
                "properties": {
                    "color": color,
                    "radius": 4 + min(8, kw / 15),
                    "z": 2,
                    "label": f"{label}: {units} WE, ca. {fmt(kw)} kW, {fmt(d, 1)} m",
                },
            }
        )
        rows.append(
            {
                "_feature": index,
                "Gebäude": label,
                "WE": units,
                "Leistung kW": round(kw),
                "Abstand m": round(d, 1),
            }
        )
    rows.sort(key=lambda r: -r["Leistung kW"])
    return result(
        features,
        legend=[
            {"color": GREEN, "label": "< 10 m zum Netz"},
            {"color": YELLOW, "label": "10–20 m"},
            {"color": ORANGE, "label": f"20–{fmt(distance)} m"},
        ],
        stats=[
            {"label": "Gebäude mit Potenzial", "value": str(len(found))},
            {"label": "Anschlussleistung (geschätzt)", "value": f"{fmt(total_kw)} kW"},
            {"label": "Hausanschlussleitungen", "value": f"ca. {fmt(total_len)} m"},
        ],
        tables=[
            {
                "title": "Anschlusspotenzial",
                "columns": ["Gebäude", "WE", "Leistung kW", "Abstand m"],
                "rows": rows,
            }
        ],
    )


DENSITY_CLASSES = [
    (70, "#e5e7eb", "< 70 MWh/(ha·a): kein technisches Potenzial"),
    (175, "#fde68a", "70–175: Neubau mit Niedertemperatur"),
    (415, "#fb923c", "175–415: empfohlen bei Bestand"),
    (1050, "#ef4444", "415–1050: sehr gut geeignet"),
    (math.inf, "#7f1d1d", "> 1050: sehr hohe Dichte"),
]


def density(
    project: int,
    cell: float = 100.0,
    full_load_hours: float = 1800.0,
    kw_per_unit: float = 8.0,
    include_potential: bool = True,
    **_,
) -> dict:
    """Heat demand density per grid cell in MWh/(ha·a) (heat planning classes)."""
    cell = max(25.0, min(float(cell), 500.0))
    demand = defaultdict(float)
    stations = HeatSubstation.objects.filter(project_id=project)
    covered = set()
    for s in stations:
        key = (math.floor(s.geom.x / cell), math.floor(s.geom.y / cell))
        demand[key] += (s.connected_load_kw or 0) * full_load_hours / 1000
        if s.address_id:
            covered.add(s.address_id)
    if include_potential:
        for uuid, _street, _nr, _sfx, x, y, units in _addresses_with_units(project):
            if uuid in covered:
                continue
            key = (math.floor(x / cell), math.floor(y / cell))
            demand[key] += max(units, 1) * kw_per_unit * full_load_hours / 1000
    area_ha = cell * cell / 10_000
    features = []
    counts = defaultdict(int)
    for (i, j), mwh in demand.items():
        value = mwh / area_ha
        color, label = next((c, t) for limit, c, t in DENSITY_CLASSES if value < limit)
        counts[label] += 1
        poly = Polygon.from_bbox((i * cell, j * cell, (i + 1) * cell, (j + 1) * cell))
        poly.srid = SRID
        f = feature(
            poly,
            fill=color,
            color="rgba(0,0,0,0.25)",
            width=1,
            z=-1,
            label=f"{fmt(value)} MWh/(ha·a) – {fmt(mwh)} MWh/a",
        )
        f["properties"]["fill"] = _alpha(color, 0.6)
        features.append(f)
    total = sum(demand.values())
    return result(
        features,
        legend=[{"color": c, "label": t} for _limit, c, t in DENSITY_CLASSES],
        stats=[
            {"label": "Wärmebedarf gesamt", "value": f"{fmt(total)} MWh/a"},
            {"label": "Rasterweite", "value": f"{fmt(cell)} m"},
        ]
        + [
            {"label": t.split(":")[0], "value": f"{n} Zellen"}
            for t, n in counts.items()
        ],
    )


def _alpha(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def u_value(dn: int | None, series: int | None) -> float:
    """Heat loss coefficient of one bonded pipe in W/(m·K), typical KMR values."""
    dn = dn or 100
    base = 0.16 + 0.0011 * dn
    return base * {1: 1.0, 2: 0.85, 3: 0.75}.get(series or 1, 1.0)


def losses(
    project: int,
    ground_temperature: float = 10.0,
    full_load_hours: float = 1800.0,
    **_,
) -> dict:
    """Heat loss per pipe (supply and return of a pair) and per year."""
    features, rows = [], []
    total_w = 0.0
    for pipe in HeatPipe.objects.filter(project_id=project):
        ts = pipe.supply_temperature or 80
        tr = pipe.return_temperature or 50
        u = u_value(pipe.diameter_dn, pipe.insulation_series)
        if pipe.medium == "return":
            w_per_m = u * (tr - ground_temperature)
        elif pipe.medium == "supply":
            w_per_m = u * (ts - ground_temperature)
        else:
            w_per_m = u * (ts - ground_temperature) + u * (tr - ground_temperature)
        length = pipe.length or pipe.geom.length
        watts = w_per_m * length
        total_w += watts
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=classify(w_per_m, [25, 40, 60], [GREEN, YELLOW, ORANGE, RED]),
                width=2 + min(6, (pipe.diameter_dn or 50) / 60),
                label=f"{pipe.name or 'Leitung'}: {fmt(w_per_m, 1)} W/m, {fmt(watts / 1000, 2)} kW",
            )
        )
        rows.append(
            {
                "_feature": index,
                "Leitung": pipe.name or "–",
                "DN": pipe.diameter_dn,
                "Serie": pipe.insulation_series,
                "W/m": round(w_per_m, 1),
                "Verlust kW": round(watts / 1000, 2),
                "MWh/a": round(watts * 8760 / 1e6, 1),
            }
        )
    delivered = (
        sum(
            s.connected_load_kw or 0
            for s in HeatSubstation.objects.filter(project_id=project)
        )
        * full_load_hours
        / 1000
    )
    loss_mwh = total_w * 8760 / 1e6
    rows.sort(key=lambda r: -r["Verlust kW"])
    return result(
        features,
        legend=[
            {"color": GREEN, "label": "< 25 W/m"},
            {"color": YELLOW, "label": "25–40 W/m"},
            {"color": ORANGE, "label": "40–60 W/m"},
            {"color": RED, "label": "> 60 W/m"},
        ],
        stats=[
            {"label": "Wärmeverlust", "value": f"{fmt(total_w / 1000)} kW"},
            {"label": "Verlust pro Jahr", "value": f"{fmt(loss_mwh)} MWh/a"},
            {
                "label": "Abgesetzte Wärme (geschätzt)",
                "value": f"{fmt(delivered)} MWh/a",
            },
            {
                "label": "Netzverlust-Anteil",
                "value": f"{fmt(loss_mwh / (loss_mwh + delivered) * 100, 1)} %"
                if delivered
                else "–",
            },
        ],
        tables=[
            {
                "title": "Leitungen nach Verlust",
                "columns": ["Leitung", "DN", "Serie", "W/m", "Verlust kW", "MWh/a"],
                "rows": rows[:300],
            }
        ],
    )


def _nearest_pipes(project: int, table: str, tolerance: float) -> dict:
    """uuid of a point feature -> uuid of the nearest heat pipe within ``tolerance``."""
    sql = f"""
        SELECT s.uuid, n.uuid FROM public.{table} s
        CROSS JOIN LATERAL (
            SELECT p.uuid, p.geom FROM public.heat_pipe p WHERE p.project_id = %(p)s
            ORDER BY p.geom <-> s.geom LIMIT 1
        ) n
        WHERE s.project_id = %(p)s AND ST_DWithin(n.geom, s.geom, %(t)s)
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"p": project, "t": tolerance})
        return dict(cursor.fetchall())


def _friction(re: float, roughness_m: float, d: float) -> float:
    if re < 2300:
        return 64 / max(re, 1)
    return 0.25 / math.log10(roughness_m / (3.7 * d) + 5.74 / re**0.9) ** 2


def hydraulics(
    project: int,
    delta_t: float = 30.0,
    simultaneity: float = 0.8,
    roughness_mm: float = 0.05,
    max_r: float = 200.0,
    max_v: float = 2.0,
    station_dp_bar: float = 1.0,
    **_,
) -> dict:
    """Flows, velocities and pressure losses; the hydraulically worst substation.

    The connected loads of the substations (times the simultaneity factor)
    flow from the nearest source along the shortest path. Pressure loss per
    metre from Darcy-Weisbach (Swamee-Jain); supply and return are assumed
    equal, so the pump needs twice the worst path loss plus the station
    differential pressure.
    """
    pipes = list(HeatPipe.objects.filter(project_id=project))
    if not pipes:
        return result(stats=[{"label": "Hinweis", "value": "Keine Wärmeleitungen"}])
    graph = LineGraph(pipes)
    sources = list(
        HeatStructure.objects.filter(project_id=project, structure_type__is_source=True)
    )
    roots = [node_key(s.geom.x, s.geom.y) for s in sources]
    dist, parent = graph.shortest_tree(roots)
    by_pk = {p.pk: p for p in pipes}

    loads = []
    stations = list(HeatSubstation.objects.filter(project_id=project))
    station_node = {}
    nearest = _nearest_pipes(project, "heat_substation", CONNECTION_TOLERANCE)
    for s in stations:
        near = by_pk.get(nearest.get(s.pk))
        if near is None:
            continue
        node = graph.nearest_node_of(near, s.geom)
        # The pipe the station sits on carries its load too.
        a, b = graph.ends[near.pk]
        far = b if node == a else a
        use = far if dist.get(far, math.inf) > dist.get(node, math.inf) else node
        station_node[s.pk] = use
        loads.append((use, (s.connected_load_kw or 0) * simultaneity))
    load_kw, _count = accumulate_on_tree(parent, loads)

    rho, cp, nu = 970.0, 4.19, 0.35e-6
    roughness = roughness_mm / 1000
    info = {}
    for pk, kw in load_kw.items():
        pipe = by_pk[pk]
        d = (pipe.diameter_dn or 50) / 1000 * 0.95
        m_dot = kw / (cp * delta_t)  # kg/s
        q = m_dot / rho
        v = q / (math.pi * d * d / 4)
        re = v * d / nu
        r = _friction(re, roughness, d) / d * rho * v * v / 2 if v > 0 else 0.0
        info[pk] = {
            "kw": kw,
            "v": v,
            "r": r,
            "dp": r * (pipe.length or pipe.geom.length),
        }

    # Pressure loss from the source to every node along the tree.
    node_dp = {}

    def path_dp(node):
        chain = []
        while node in parent and node not in node_dp:
            chain.append(node)
            pipe, node = parent[node]
        base = node_dp.get(node, 0.0)
        for n in reversed(chain):
            pipe, _prev = parent[n]
            base += info.get(pipe.pk, {}).get("dp", 0.0)
            node_dp[n] = base
        return node_dp.get(chain[0], base) if chain else base

    worst = None
    for s in stations:
        node = station_node.get(s.pk)
        if node is None:
            continue
        dp = path_dp(node)
        if worst is None or dp > worst[0]:
            worst = (dp, s)

    features, rows = [], []
    over = 0
    for pipe in pipes:
        i = info.get(pipe.pk)
        if i is None:
            features.append(
                feature(pipe.geom_3857, color=GREY, width=2, label=pipe.name)
            )
            continue
        bad = i["r"] > max_r or i["v"] > max_v
        over += bad
        color = classify(i["r"], [max_r * 0.5, max_r], [GREEN, YELLOW, RED])
        if i["v"] > max_v:
            color = RED
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=color,
                width=2 + min(6, math.sqrt(i["kw"]) / 15),
                z=2 if bad else 0,
                label=f"{pipe.name or 'Leitung'} DN {pipe.diameter_dn}: {fmt(i['kw'])} kW, "
                f"v = {fmt(i['v'], 2)} m/s, R = {fmt(i['r'])} Pa/m",
            )
        )
        if bad:
            rows.append(
                {
                    "_feature": index,
                    "Leitung": pipe.name or "–",
                    "DN": pipe.diameter_dn,
                    "Last kW": round(i["kw"]),
                    "v m/s": round(i["v"], 2),
                    "R Pa/m": round(i["r"]),
                }
            )
    if worst:
        features.append(
            feature(
                worst[1].geom_3857,
                color=RED,
                radius=10,
                z=5,
                label=f"Schlechtpunkt: {worst[1].name or 'Station'}",
            )
        )
    pump_bar = (2 * worst[0] / 1e5 + station_dp_bar) if worst else None
    rows.sort(key=lambda r: -r["R Pa/m"])
    return result(
        features,
        legend=[
            {"color": GREEN, "label": f"R < {fmt(max_r / 2)} Pa/m"},
            {"color": YELLOW, "label": f"R {fmt(max_r / 2)}–{fmt(max_r)} Pa/m"},
            {
                "color": RED,
                "label": f"R > {fmt(max_r)} Pa/m oder v > {fmt(max_v, 1)} m/s",
            },
            {"color": GREY, "label": "ohne Durchfluss"},
        ],
        stats=[
            {
                "label": "Schlechtpunkt",
                "value": worst[1].name or "Station" if worst else "–",
            },
            {
                "label": "Druckverlust bis Schlechtpunkt (Vorlauf)",
                "value": f"{fmt(worst[0] / 1e5, 2)} bar" if worst else "–",
            },
            {
                "label": "Erforderliche Pumpenförderhöhe",
                "value": f"{fmt(pump_bar, 2)} bar" if pump_bar else "–",
            },
            {"label": "Engpässe", "value": str(over)},
            {"label": "Gleichzeitigkeit", "value": fmt(simultaneity, 2)},
        ],
        tables=[
            {
                "title": "Engpässe",
                "columns": ["Leitung", "DN", "Last kW", "v m/s", "R Pa/m"],
                "rows": rows,
            }
        ],
    )


ANALYSES = {
    "densification": densification,
    "density": density,
    "losses": losses,
    "hydraulics": hydraulics,
}

__all__ = ["ANALYSES", "BLUE"]
