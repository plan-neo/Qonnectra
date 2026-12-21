"""Sewer analyses: slope check, longitudinal section, catchments, CCTV inspection
and rehabilitation planning."""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict, deque
from datetime import date, datetime

from django.conf import settings
from django.db import connection, transaction

from apps.sewer.models import SewerDamage, SewerManhole, SewerPipe

from .common import (
    BLUE,
    DARK,
    GREEN,
    GREY,
    ORANGE,
    RED,
    YELLOW,
    classify,
    feature,
    fmt,
    geojson,
    node_key,
    point_from_3857,
    result,
)

SRID = int(getattr(settings, "DEFAULT_SRID", 25832))
CLASS_COLORS = ["#7f1d1d", RED, ORANGE, YELLOW, "#84cc16", GREEN]


def _pipes(project):
    return list(
        SewerPipe.objects.filter(project_id=project).only(
            "uuid",
            "name",
            "geom",
            "geom_3857",
            "diameter_dn",
            "invert_start",
            "invert_end",
            "slope",
            "length",
            "condition_class",
            "inspection_date",
            "year",
            "pipe_type",
            "system",
        )
    )


def pipe_slope(pipe) -> float | None:
    """Slope in ‰ from the invert levels, else the stored value."""
    if pipe.invert_start is not None and pipe.invert_end is not None and pipe.length:
        return (pipe.invert_start - pipe.invert_end) / pipe.length * 1000
    return pipe.slope


def required_slope(dn: int | None, fixed: float) -> float:
    """Minimum slope in ‰: a fixed value, else the rule of thumb 1:DN."""
    if fixed > 0:
        return fixed
    return 1000 / dn if dn else 3.0


def slope_check(project: int, fixed_min: float = 0.0, **_) -> dict:
    """Sewers with reverse slope or less than the minimum slope."""
    features, rows = [], []
    counts = defaultdict(lambda: [0, 0.0])
    for pipe in _pipes(project):
        if pipe.pipe_type == "pressure":
            continue
        slope = pipe_slope(pipe)
        need = required_slope(pipe.diameter_dn, fixed_min)
        if slope is None:
            kind, color = "unknown", GREY
        elif slope < 0:
            kind, color = "reverse", RED
        elif slope < need:
            kind, color = "flat", ORANGE
        else:
            kind, color = "ok", GREEN
        counts[kind][0] += 1
        counts[kind][1] += pipe.length or 0
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=color,
                width=3 if kind == "ok" else 5,
                z=0 if kind == "ok" else 2,
                label=f"{pipe.name or 'Haltung'}: {fmt(slope or 0, 1)} ‰ (min. {fmt(need, 1)} ‰)",
            )
        )
        if kind in ("reverse", "flat", "unknown"):
            rows.append(
                {
                    "_feature": index,
                    "Haltung": pipe.name or "–",
                    "DN": pipe.diameter_dn,
                    "Gefälle ‰": round(slope, 2) if slope is not None else None,
                    "Mindestgefälle ‰": round(need, 2),
                    "Befund": {
                        "reverse": "Gegengefälle",
                        "flat": "zu flach",
                        "unknown": "Daten fehlen",
                    }[kind],
                }
            )
    rows.sort(key=lambda r: (r["Befund"] != "Gegengefälle", r["Gefälle ‰"] or 0))
    labels = {
        "reverse": ("Gegengefälle", RED),
        "flat": ("zu geringes Gefälle", ORANGE),
        "ok": ("in Ordnung", GREEN),
        "unknown": ("Sohlhöhen fehlen", GREY),
    }
    return result(
        features,
        legend=[{"color": c, "label": t} for t, c in labels.values()],
        stats=[
            {"label": labels[k][0], "value": f"{counts[k][0]} ({fmt(counts[k][1])} m)"}
            for k in ("reverse", "flat", "ok", "unknown")
        ],
        tables=[
            {
                "title": "Auffällige Haltungen",
                "columns": ["Haltung", "DN", "Gefälle ‰", "Mindestgefälle ‰", "Befund"],
                "rows": rows,
            }
        ],
    )


def _downstream_graph(pipes):
    out_of = defaultdict(list)
    into = defaultdict(list)
    ends = {}
    for p in pipes:
        a = node_key(*p.geom.coords[0])
        b = node_key(*p.geom.coords[-1])
        ends[p.pk] = (a, b)
        out_of[a].append(p)
        into[b].append(p)
    return out_of, into, ends


def profile(project: int, x: float | None = None, y: float | None = None, **_) -> dict:
    """Longitudinal section from the clicked manhole/sewer down to the outlet."""
    if x is None or y is None:
        return result(
            stats=[{"label": "Hinweis", "value": "Startschacht in der Karte anklicken"}]
        )
    point = point_from_3857(x, y, SRID)
    pipes = _pipes(project)
    out_of, _into, ends = _downstream_graph(pipes)
    manholes = {
        node_key(m.geom.x, m.geom.y): m
        for m in SewerManhole.objects.filter(project_id=project)
    }
    # Start: nearest manhole (25 m) or the upstream end of the nearest sewer.
    best = None
    for key, m in manholes.items():
        d = m.geom.distance(point)
        if d <= 25 and (best is None or d < best[0]):
            best = (d, key)
    if best is None:
        near = min(pipes, key=lambda p: p.geom.distance(point), default=None)
        if near is None or near.geom.distance(point) > 25:
            return result(
                stats=[{"label": "Hinweis", "value": "Kein Schacht in der Nähe"}]
            )
        start = ends[near.pk][0]
    else:
        start = best[1]

    path, node, seen = [], start, set()
    while node in out_of and len(path) < 300:
        candidates = [
            p for p in out_of[node] if p.pk not in seen and p.pipe_type != "pressure"
        ]
        candidates = candidates or [p for p in out_of[node] if p.pk not in seen]
        if not candidates:
            break
        pipe = max(candidates, key=lambda p: p.diameter_dn or 0)
        seen.add(pipe.pk)
        path.append(pipe)
        node = ends[pipe.pk][1]
    if not path:
        return result(
            stats=[{"label": "Hinweis", "value": "Kein Abfluss von diesem Schacht"}]
        )

    chainage, stations, segments, features = 0.0, [], [], []
    first = manholes.get(ends[path[0].pk][0])
    stations.append(_station(first, 0.0, path[0].invert_start))
    for pipe in path:
        length = pipe.length or pipe.geom.length
        segments.append(
            {
                "x0": round(chainage, 2),
                "x1": round(chainage + length, 2),
                "inv0": pipe.invert_start,
                "inv1": pipe.invert_end,
                "dn": pipe.diameter_dn,
                "name": pipe.name,
                "slope": round(pipe_slope(pipe), 2)
                if pipe_slope(pipe) is not None
                else None,
            }
        )
        chainage += length
        features.append(feature(pipe.geom_3857, color=BLUE, width=6, label=pipe.name))
        m = manholes.get(ends[pipe.pk][1])
        stations.append(_station(m, chainage, pipe.invert_end))
    for s in stations:
        if s.get("_geom") is not None:
            features.append(
                feature(
                    s.pop("_geom"), color=DARK, radius=5, label=s["name"] or "Schacht"
                )
            )
        else:
            s.pop("_geom", None)
    drops = [s["invert"] for s in stations if s["invert"] is not None]
    return result(
        features,
        legend=[{"color": BLUE, "label": "Fließweg"}],
        stats=[
            {"label": "Länge", "value": f"{fmt(chainage)} m"},
            {"label": "Haltungen", "value": str(len(path))},
            {
                "label": "Höhenunterschied Sohle",
                "value": f"{fmt(drops[0] - drops[-1], 2)} m" if len(drops) > 1 else "–",
            },
        ],
        tables=[
            {
                "title": "Haltungen im Längsschnitt",
                "columns": [
                    "Station m",
                    "Haltung",
                    "DN",
                    "Sohle oben",
                    "Sohle unten",
                    "Gefälle ‰",
                ],
                "rows": [
                    {
                        "_feature": i,
                        "Station m": seg["x0"],
                        "Haltung": seg["name"] or "–",
                        "DN": seg["dn"],
                        "Sohle oben": seg["inv0"],
                        "Sohle unten": seg["inv1"],
                        "Gefälle ‰": seg["slope"],
                    }
                    for i, seg in enumerate(segments)
                ],
            }
        ],
        profile={"stations": stations, "segments": segments},
    )


def _station(manhole, chainage, fallback_invert):
    if manhole is None:
        return {
            "x": round(chainage, 2),
            "name": None,
            "cover": None,
            "invert": fallback_invert,
            "_geom": None,
        }
    return {
        "x": round(chainage, 2),
        "name": manhole.name,
        "cover": manhole.cover_level,
        "invert": manhole.invert_level
        if manhole.invert_level is not None
        else fallback_invert,
        "_geom": manhole.geom_3857,
    }


def _connections_per_pipe(project: int) -> dict:
    """Residential units of the house connections draining into each sewer."""
    sql = """
        SELECT nearest.pipe, COUNT(*) AS houses,
               COALESCE(SUM(units.n), 0) AS units
        FROM public.sewer_service_connection c
        CROSS JOIN LATERAL (
            SELECT p.uuid AS pipe FROM public.sewer_pipe p
            WHERE p.project_id = %(p)s
            ORDER BY p.geom <-> ST_EndPoint(c.geom) LIMIT 1
        ) nearest
        LEFT JOIN LATERAL (
            SELECT COUNT(*) AS n FROM public.residential_unit r
            WHERE r.uuid_address = c.address_id
        ) units ON TRUE
        WHERE c.project_id = %(p)s
        GROUP BY nearest.pipe
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"p": project})
        return {
            row[0]: (int(row[1]), int(max(row[2], row[1]))) for row in cursor.fetchall()
        }


def catchment(
    project: int,
    persons_per_unit: float = 2.0,
    x: float | None = None,
    y: float | None = None,
    **_,
) -> dict:
    """Houses and inhabitants draining through every sewer (cumulated downstream).

    With a clicked point the catchment of that sewer is highlighted and its
    area (hull of the connected buildings) reported.
    """
    pipes = _pipes(project)
    by_pk = {p.pk: p for p in pipes}
    out_of, into, ends = _downstream_graph(pipes)
    own = _connections_per_pipe(project)

    # Kahn order from the upstream ends.
    indegree = {p.pk: len(into.get(ends[p.pk][0], [])) for p in pipes}
    queue = deque(pk for pk, n in indegree.items() if n == 0)
    total_houses = {pk: own.get(pk, (0, 0))[0] for pk in by_pk}
    total_units = {pk: own.get(pk, (0, 0))[1] for pk in by_pk}
    done = 0
    while queue:
        pk = queue.popleft()
        done += 1
        for nxt in out_of.get(ends[pk][1], []):
            total_houses[nxt.pk] += total_houses[pk]
            total_units[nxt.pk] += total_units[pk]
            indegree[nxt.pk] -= 1
            if indegree[nxt.pk] == 0:
                queue.append(nxt.pk)

    highlight, picked = set(), None
    extra_stats = []
    if x is not None and y is not None:
        point = point_from_3857(x, y, SRID)
        picked = min(pipes, key=lambda p: p.geom.distance(point), default=None)
        if picked is not None and picked.geom.distance(point) <= 25:
            stack, highlight = [picked.pk], {picked.pk}
            while stack:
                pk = stack.pop()
                for up in into.get(ends[pk][0], []):
                    if up.pk not in highlight:
                        highlight.add(up.pk)
                        stack.append(up.pk)
            hull_sql = """
                SELECT ST_Area(ST_ConvexHull(ST_Collect(a.geom))) / 10000,
                       ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_ConvexHull(ST_Collect(a.geom)), 10), 3857))
                FROM public.sewer_service_connection c
                JOIN public.address a ON a.uuid = c.address_id
                CROSS JOIN LATERAL (
                    SELECT p.uuid FROM public.sewer_pipe p WHERE p.project_id = %(p)s
                    ORDER BY p.geom <-> ST_EndPoint(c.geom) LIMIT 1
                ) n
                WHERE c.project_id = %(p)s AND n.uuid = ANY(%(pipes)s)
            """
            with connection.cursor() as cursor:
                cursor.execute(hull_sql, {"p": project, "pipes": list(highlight)})
                area, hull = cursor.fetchone()
            extra_stats = [
                {"label": "Gewählte Haltung", "value": picked.name or "–"},
                {"label": "Einzugsgebiet", "value": f"{fmt(area or 0, 2)} ha"},
                {"label": "Haltungen oberhalb", "value": str(len(highlight))},
                {"label": "Gebäude", "value": str(total_houses[picked.pk])},
                {
                    "label": "Einwohner (geschätzt)",
                    "value": fmt(total_units[picked.pk] * persons_per_unit),
                },
            ]
        else:
            picked, hull = None, None
    else:
        hull = None

    stops = [10, 50, 200, 500]
    colors = ["#bfdbfe", "#60a5fa", BLUE, "#1e40af", "#172554"]
    features = []
    if hull:
        import json

        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(hull),
                "properties": {
                    "fill": "rgba(234,88,12,0.15)",
                    "color": ORANGE,
                    "width": 2,
                    "z": -1,
                },
            }
        )
    rows = []
    for pipe in pipes:
        inhabitants = total_units[pipe.pk] * persons_per_unit
        on = pipe.pk in highlight
        index = len(features)
        features.append(
            feature(
                pipe.geom_3857,
                color=ORANGE if on else classify(inhabitants, stops, colors),
                width=2 + min(6, math.log10(inhabitants + 1) * 2),
                z=2 if on else 0,
                label=f"{pipe.name or 'Haltung'}: {total_houses[pipe.pk]} Gebäude, "
                f"{fmt(inhabitants)} Einwohner",
            )
        )
        rows.append(
            {
                "_feature": index,
                "Haltung": pipe.name or "–",
                "DN": pipe.diameter_dn,
                "Gebäude": total_houses[pipe.pk],
                "Einwohner": round(inhabitants),
            }
        )
    rows.sort(key=lambda r: -r["Einwohner"])
    legend = [
        {"color": c, "label": t}
        for c, t in zip(
            colors, ["< 10 EW", "10–50 EW", "50–200 EW", "200–500 EW", "> 500 EW"]
        )
    ]
    if highlight:
        legend.append({"color": ORANGE, "label": "Einzugsgebiet der gewählten Haltung"})
    return result(
        features,
        legend=legend,
        stats=extra_stats
        + [
            {
                "label": "Angeschlossene Gebäude",
                "value": str(sum(v[0] for v in own.values())),
            },
            {
                "label": "Einwohner gesamt (geschätzt)",
                "value": fmt(sum(v[1] for v in own.values()) * persons_per_unit),
            },
        ],
        tables=[
            {
                "title": "Haltungen nach Einwohnern oberhalb",
                "columns": ["Haltung", "DN", "Gebäude", "Einwohner"],
                "rows": rows[:300],
            }
        ],
    )


def inspection(project: int, max_age_years: int = 10, **_) -> dict:
    """Condition classes, inspection age and damages of the sewers."""
    today = date.today()
    features, rows = [], []
    overdue = 0
    counts = defaultdict(int)
    for pipe in _pipes(project):
        cls = pipe.condition_class
        counts["–" if cls is None else str(cls)] += 1
        age = (
            (today - pipe.inspection_date).days / 365.25
            if pipe.inspection_date
            else None
        )
        late = age is None or age > max_age_years
        overdue += late
        features.append(
            feature(
                pipe.geom_3857,
                color=GREY if cls is None else CLASS_COLORS[cls],
                width=4,
                label=f"{pipe.name or 'Haltung'}: ZK {cls if cls is not None else '–'}, "
                f"inspiziert {pipe.inspection_date or 'nie'}",
            )
        )
    damages = SewerDamage.objects.filter(project_id=project).select_related("pipe")
    for d in damages:
        index = len(features)
        cls = d.condition_class
        features.append(
            feature(
                d.geom_3857,
                color=GREY if cls is None else CLASS_COLORS[cls],
                radius=5,
                z=3,
                label=f"{d.code or 'Schaden'} (ZK {cls if cls is not None else '–'})",
            )
        )
        rows.append(
            {
                "_feature": index,
                "Haltung": d.pipe.name if d.pipe else "–",
                "Station m": d.position,
                "Code": d.code,
                "ZK": cls,
                "Datum": d.inspection_date.isoformat() if d.inspection_date else None,
            }
        )
    rows.sort(key=lambda r: (r["ZK"] if r["ZK"] is not None else 9))
    return result(
        features,
        legend=[
            {
                "color": CLASS_COLORS[i],
                "label": f"ZK {i}{' (sofort)' if i == 0 else ''}",
            }
            for i in range(6)
        ]
        + [{"color": GREY, "label": "nicht inspiziert"}],
        stats=[
            {"label": f"Zustandsklasse {k}", "value": str(v)}
            for k, v in sorted(counts.items())
        ]
        + [
            {
                "label": f"Inspektion älter als {max_age_years} Jahre",
                "value": str(overdue),
            }
        ],
        tables=[
            {
                "title": "Schäden",
                "columns": ["Haltung", "Station m", "Code", "ZK", "Datum"],
                "rows": rows,
            }
        ],
    )


INSPECTION_COLUMNS = ["Haltung", "Station", "Code", "Klasse", "Datum", "Bemerkung"]


def import_inspection(project: int, content: bytes) -> dict:
    """Import CCTV findings from CSV (``;``-separated, columns INSPECTION_COLUMNS).

    Every row becomes a damage on the named sewer at the given station; the
    sewer gets the worst (lowest) class and the latest date of its findings.
    """
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(
        io.StringIO(text), delimiter=";" if ";" in text.split("\n")[0] else ","
    )
    pipes = {p.name: p for p in SewerPipe.objects.filter(project_id=project) if p.name}
    created, errors = 0, []
    worst: dict = {}
    with transaction.atomic():
        for line, row in enumerate(reader, start=2):
            name = (row.get("Haltung") or "").strip()
            pipe = pipes.get(name)
            if pipe is None:
                errors.append(f"Zeile {line}: Haltung '{name}' nicht gefunden")
                continue
            try:
                station = float((row.get("Station") or "0").replace(",", "."))
                cls = int(row.get("Klasse") or "")
                if not 0 <= cls <= 5:
                    raise ValueError
            except ValueError:
                errors.append(f"Zeile {line}: Station oder Klasse ungültig")
                continue
            raw_date = (row.get("Datum") or "").strip()
            day = None
            for pattern in ("%Y-%m-%d", "%d.%m.%Y"):
                try:
                    day = datetime.strptime(raw_date, pattern).date()
                    break
                except ValueError:
                    pass
            station = max(0.0, min(station, pipe.geom.length))
            point = pipe.geom.interpolate(station)
            point.srid = pipe.geom.srid
            SewerDamage.objects.create(
                project_id=project,
                pipe=pipe,
                code=(row.get("Code") or "").strip()[:20] or None,
                condition_class=cls,
                position=station,
                inspection_date=day,
                comment=(row.get("Bemerkung") or "").strip() or None,
                geom=point,
            )
            created += 1
            prev = worst.get(pipe.pk)
            worst[pipe.pk] = (
                min(cls, prev[0]) if prev else cls,
                max(filter(None, [day, prev[1] if prev else None]), default=None),
            )
        for pk, (cls, day) in worst.items():
            SewerPipe.objects.filter(pk=pk).update(
                condition_class=cls, **({"inspection_date": day} if day else {})
            )
    return {"created": created, "pipes": len(worst), "errors": errors[:50]}


MEASURES = {
    "replace": ("Erneuerung", lambda dn: 650 + 2.2 * (dn or 300)),
    "renovate": ("Renovierung (Inliner)", lambda dn: 280 + 1.1 * (dn or 300)),
    "repair": ("Reparatur", lambda dn: 120 + 0.3 * (dn or 300)),
}


def rehabilitation(
    project: int, budget: float = 500_000, start_year: int | None = None, **_
) -> dict:
    """Measure, cost and year per sewer from its condition class and damages."""
    start_year = int(start_year or date.today().year + 1)
    damage_count = defaultdict(int)
    for pk in SewerDamage.objects.filter(project_id=project).values_list(
        "pipe_id", flat=True
    ):
        damage_count[pk] += 1
    candidates = []
    for pipe in _pipes(project):
        cls = pipe.condition_class
        if cls is None or cls >= 4:
            continue
        if cls <= 1:
            measure = (
                "replace" if damage_count[pipe.pk] >= 3 or cls == 0 else "renovate"
            )
        elif cls == 2:
            measure = "renovate"
        else:
            measure = "repair"
        name, cost_per_m = MEASURES[measure]
        length = pipe.length or pipe.geom.length
        cost = cost_per_m(pipe.diameter_dn) * (
            length if measure != "repair" else max(2, damage_count[pipe.pk] or 1) * 2
        )
        candidates.append((cls, -damage_count[pipe.pk], -length, pipe, name, cost))
    candidates.sort(key=lambda c: c[:3])

    year, spent, plan = start_year, 0.0, []
    for cls, _neg_d, _neg_l, pipe, name, cost in candidates:
        if spent + cost > budget and spent > 0:
            year += 1
            spent = 0.0
        spent += cost
        plan.append((pipe, cls, name, cost, year))
    last = plan[-1][4] if plan else start_year
    palette = [RED, ORANGE, YELLOW, "#84cc16", GREEN, "#0ea5e9", BLUE, "#7c3aed"]
    features, rows = [], []
    for pipe, cls, name, cost, y in plan:
        index = len(features)
        color = palette[min(y - start_year, len(palette) - 1)]
        features.append(
            feature(
                pipe.geom_3857, color=color, width=5, label=f"{pipe.name}: {name} {y}"
            )
        )
        rows.append(
            {
                "_feature": index,
                "Jahr": y,
                "Haltung": pipe.name or "–",
                "DN": pipe.diameter_dn,
                "ZK": cls,
                "Maßnahme": name,
                "Kosten €": round(cost),
            }
        )
    by_measure = defaultdict(float)
    for _p, _c, name, cost, _y in plan:
        by_measure[name] += cost
    years = sorted({y for *_, y in plan})
    return result(
        features,
        legend=[
            {"color": palette[min(y - start_year, len(palette) - 1)], "label": str(y)}
            for y in years[: len(palette)]
        ],
        stats=[
            {"label": "Haltungen mit Maßnahme", "value": str(len(plan))},
            {"label": "Gesamtkosten", "value": f"{fmt(sum(p[3] for p in plan))} €"},
            {"label": "Zeitraum", "value": f"{start_year}–{last}" if plan else "–"},
        ]
        + [{"label": k, "value": f"{fmt(v)} €"} for k, v in by_measure.items()],
        tables=[
            {
                "title": "Sanierungsplan",
                "columns": ["Jahr", "Haltung", "DN", "ZK", "Maßnahme", "Kosten €"],
                "rows": rows,
            }
        ],
    )


ANALYSES = {
    "slope": slope_check,
    "profile": profile,
    "catchment": catchment,
    "inspection": inspection,
    "rehab": rehabilitation,
}

__all__ = ["ANALYSES", "import_inspection", "INSPECTION_COLUMNS", "geojson"]
