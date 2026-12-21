"""Spatial analyses across the utilities (fibre, water, sewer, heat).

All analyses work on the line networks of a project in the project SRID
(metres) and return geometries as GeoJSON in EPSG:3857 for the map.

* :func:`co_location` - where the lines of one utility run close to those of
  others, i.e. where trenches could be shared (Mitverlegung).
* :func:`collisions` - pairs of lines of two utilities closer than the
  minimum distance of their :class:`~apps.coordination.models.DistanceRule`.
* :func:`site_overview` - per construction site: affected lines, open
  incidents and other sites at the same place and time.
"""

from __future__ import annotations

import json
from datetime import date

from django.db import connection

from .models import ConstructionSite, DistanceRule

UTILITIES = ("fiber", "water", "sewer", "heat")

# Line table, label expression and status column per utility.
SOURCES = {
    "fiber": ("public.trench", "t.id_trench", "t.status"),
    "water": ("public.water_pipe", "COALESCE(t.name, t.function)", "t.status_id"),
    "sewer": ("public.sewer_pipe", "COALESCE(t.name, t.pipe_type)", "t.status_id"),
    "heat": ("public.heat_pipe", "COALESCE(t.name, t.medium)", "t.status_id"),
}

MAX_RESULTS = 3000

# Condition that drops house connections (service lines) per utility.
NOT_SERVICE = {
    "fiber": "NOT COALESCE(t.house_connection, FALSE)",
    "water": "COALESCE(t.function, '') <> 'service'",
    "sewer": "TRUE",
    "heat": "COALESCE(t.level, '') <> 'service'",
}


def _source(utility: str, planned_only: bool = False, service: bool = True) -> str:
    """SELECT of the lines of a utility as (uuid, label, planned, geom).

    ``service=False`` leaves out house connections.
    """
    table, label, status = SOURCES[utility]
    planned = "COALESCE(st.status ILIKE 'geplant', FALSE)"
    where = (
        "t.project_id = %(project)s"
        if utility != "fiber"
        else "t.project = %(project)s"
    )
    if planned_only:
        where += f" AND {planned}"
    if not service:
        where += f" AND {NOT_SERVICE[utility]}"
    return f"""
        SELECT t.uuid, {label}::text AS label, {planned} AS planned, t.geom
        FROM {table} t
        LEFT JOIN public.attributes_status st ON st.id = {status}
        WHERE {where}
    """


def _fetch(sql: str, params: dict) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _geometry(raw: str | None):
    return json.loads(raw) if raw else None


def co_location(
    project: int,
    reference: str = "fiber",
    partners: list[str] | None = None,
    distance: float = 2.0,
    planned_only: bool = False,
    service: bool = False,
) -> dict:
    """Parts of the reference network that run close to other networks.

    Args:
        project: Project id.
        reference: Utility whose lines are checked.
        partners: Utilities to compare with (default: all others).
        distance: Maximum horizontal distance in metres.
        planned_only: Only planned lines of the reference utility.
        service: Include house connections (default: street lines only).

    Returns:
        ``features`` (shared sections per reference line and partner) and
        ``summary`` (lengths per partner, of all partners together and of the
        reference network).
    """
    partners = [p for p in (partners or UTILITIES) if p in SOURCES and p != reference]
    params = {"project": project, "d": float(distance)}
    total = _fetch(
        f"SELECT COALESCE(SUM(ST_Length(geom)), 0) AS length FROM ({_source(reference, planned_only, service)}) r",
        params,
    )[0]["length"]
    if not partners:
        return {
            "features": [],
            "summary": {"reference_length": total, "partners": {}, "any": 0},
        }

    partner_sql = " UNION ALL ".join(
        f"SELECT '{p}'::text AS utility, geom FROM ({_source(p, service=service)}) s{i}"
        for i, p in enumerate(partners)
    )
    sql = f"""
        WITH a AS ({_source(reference, planned_only, service)}),
        b AS ({partner_sql}),
        zone AS (
            SELECT a.uuid, b.utility, ST_Buffer(ST_Collect(b.geom), %(d)s, 'quad_segs=4') AS geom
            FROM a JOIN b ON ST_DWithin(a.geom, b.geom, %(d)s)
            GROUP BY a.uuid, b.utility
        ),
        shared AS (
            SELECT a.uuid, a.label, a.planned, z.utility,
                   ST_Intersection(a.geom, z.geom) AS geom
            FROM zone z JOIN a ON a.uuid = z.uuid
        )
        SELECT uuid, label, planned, utility, ST_Length(geom) AS length,
               ST_AsGeoJSON(ST_Transform(geom, 3857), 2) AS geometry
        FROM shared WHERE ST_Length(geom) > 0.5
        ORDER BY length DESC
        LIMIT {MAX_RESULTS}
    """
    rows = _fetch(sql, params)

    any_sql = f"""
        WITH a AS ({_source(reference, planned_only, service)}),
        b AS ({partner_sql}),
        zone AS (
            SELECT a.uuid, ST_Buffer(ST_Collect(b.geom), %(d)s, 'quad_segs=4') AS geom
            FROM a JOIN b ON ST_DWithin(a.geom, b.geom, %(d)s)
            GROUP BY a.uuid
        )
        SELECT COALESCE(SUM(ST_Length(ST_Intersection(a.geom, z.geom))), 0) AS length
        FROM zone z JOIN a ON a.uuid = z.uuid
    """
    any_length = _fetch(any_sql, params)[0]["length"]

    per_partner: dict[str, dict] = {p: {"length": 0.0, "lines": 0} for p in partners}
    features = []
    for row in rows:
        per_partner[row["utility"]]["length"] += row["length"]
        per_partner[row["utility"]]["lines"] += 1
        features.append(
            {
                "type": "Feature",
                "geometry": _geometry(row["geometry"]),
                "properties": {
                    "uuid": str(row["uuid"]),
                    "label": row["label"],
                    "planned": row["planned"],
                    "partner": row["utility"],
                    "length": round(row["length"], 1),
                },
            }
        )
    return {
        "features": features,
        "summary": {
            "reference": reference,
            "reference_length": round(total, 1),
            "partners": {
                k: {**v, "length": round(v["length"], 1)}
                for k, v in per_partner.items()
            },
            "any": round(any_length, 1),
        },
        "truncated": len(rows) >= MAX_RESULTS,
    }


def collisions(project: int, min_parallel: float = 2.0, service: bool = False) -> dict:
    """Lines of two utilities closer than their minimum distance.

    A pair whose too-close section is longer than ``min_parallel`` metres is
    a *parallel* conflict. Pairs that cross are listed as *crossing*: the
    horizontal check cannot judge them, their vertical clearance has to be
    checked on site or in the longitudinal section.

    Args:
        project: Project id.
        min_parallel: Shortest too-close parallel section that counts.
        service: Include house connections, which are often laid together
            on purpose (multi-utility house connection).

    Returns:
        ``features`` (too-close sections with both lines, distance and kind),
        ``summary`` per rule and ``rules``.
    """
    rules = list(DistanceRule.objects.all())
    features = []
    summary = []
    for rule in rules:
        if rule.utility_a not in SOURCES or rule.utility_b not in SOURCES:
            continue
        params = {"project": project, "d": rule.min_distance, "minpar": min_parallel}
        sql = f"""
            WITH a AS ({_source(rule.utility_a, service=service)}),
            b AS ({_source(rule.utility_b, service=service)}),
            near AS (
                SELECT a.uuid AS a_uuid, a.label AS a_label, b.uuid AS b_uuid,
                       b.label AS b_label, ST_Distance(a.geom, b.geom) AS distance,
                       ST_Crosses(a.geom, b.geom) AS crosses,
                       ST_Intersection(a.geom, ST_Buffer(b.geom, %(d)s, 'quad_segs=4')) AS geom
                FROM a JOIN b ON ST_DWithin(a.geom, b.geom, %(d)s)
            )
            SELECT a_uuid, a_label, b_uuid, b_label, distance, crosses,
                   ST_Length(geom) AS length,
                   ST_AsGeoJSON(ST_Transform(
                       CASE WHEN ST_IsEmpty(geom) THEN NULL ELSE geom END, 3857), 2) AS geometry
            FROM near
            WHERE crosses OR ST_Length(geom) >= %(minpar)s
            ORDER BY crosses, distance
            LIMIT {MAX_RESULTS}
        """
        rows = _fetch(sql, params)
        counts = {"parallel": 0, "crossing": 0, "length": 0.0}
        for row in rows:
            crossing_only = row["crosses"] and row["length"] <= max(
                4 * rule.min_distance, min_parallel
            )
            kind = "crossing" if crossing_only else "parallel"
            counts[kind] += 1
            if kind == "parallel":
                counts["length"] += row["length"]
            features.append(
                {
                    "type": "Feature",
                    "geometry": _geometry(row["geometry"]),
                    "properties": {
                        "kind": kind,
                        "utility_a": rule.utility_a,
                        "utility_b": rule.utility_b,
                        "uuid_a": str(row["a_uuid"]),
                        "uuid_b": str(row["b_uuid"]),
                        "label_a": row["a_label"],
                        "label_b": row["b_label"],
                        "distance": round(row["distance"], 2),
                        "min_distance": rule.min_distance,
                        "length": round(row["length"], 1),
                    },
                }
            )
        summary.append(
            {
                "utility_a": rule.utility_a,
                "utility_b": rule.utility_b,
                "min_distance": rule.min_distance,
                **counts,
                "length": round(counts["length"], 1),
            }
        )
    return {"features": features, "summary": summary}


def network_lengths_in(project: int, polygon_wkt: str, srid: int) -> dict[str, float]:
    """Length of every utility network inside a polygon, in metres."""
    result = {}
    for utility in UTILITIES:
        sql = f"""
            SELECT COALESCE(SUM(ST_Length(ST_Intersection(geom, area))), 0)
            FROM ({_source(utility)}) s,
                 (SELECT ST_GeomFromText(%(wkt)s, %(srid)s) AS area) x
            WHERE ST_Intersects(geom, area)
        """
        with connection.cursor() as cursor:
            cursor.execute(sql, {"project": project, "wkt": polygon_wkt, "srid": srid})
            result[utility] = round(cursor.fetchone()[0], 1)
    return result


def asbestos_length_in(project: int, area) -> float:
    """Length of asbestos cement water pipes inside an area, in metres."""
    sql = """
        SELECT COALESCE(SUM(ST_Length(ST_Intersection(p.geom, ST_GeomFromEWKT(%(area)s)))), 0)
        FROM public.water_pipe p
        JOIN public.water_pipe_material m ON m.id = p.material_id
        WHERE p.project_id = %(project)s
          AND (m.material ILIKE '%%asbest%%' OR m.material ILIKE 'AZ%%')
          AND ST_Intersects(p.geom, ST_GeomFromEWKT(%(area)s))
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"project": project, "area": area.ewkt})
        return round(cursor.fetchone()[0], 1)


def _overlaps(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return a_start <= b_end and b_start <= a_end


def site_overview(project: int, proximity: float = 20.0) -> list[dict]:
    """Construction sites with affected lines, incidents and conflicts.

    Two sites conflict when they lie within ``proximity`` metres of each other
    and their time spans overlap: then they should be coordinated (one open
    trench instead of two).
    """
    sites = list(ConstructionSite.objects.filter(project_id=project))
    result = []
    for site in sites:
        others = []
        for other in sites:
            if other.pk == site.pk:
                continue
            if not _overlaps(
                site.start_date, site.end_date, other.start_date, other.end_date
            ):
                continue
            if site.geom.distance(other.geom) <= proximity:
                others.append(
                    {
                        "uuid": str(other.pk),
                        "name": other.name,
                        "utilities": other.utilities,
                        "start_date": other.start_date.isoformat(),
                        "end_date": other.end_date.isoformat(),
                    }
                )
        from .models import Incident

        incidents = Incident.objects.filter(
            project_id=project,
            status__in=[Incident.Status.NEW, Incident.Status.IN_PROGRESS],
            geom__intersects=site.geom,
        ).count()
        result.append(
            {
                "uuid": str(site.pk),
                "asbestos_length": asbestos_length_in(project, site.geom),
                "lengths": network_lengths_in(project, site.geom.wkt, site.geom.srid),
                "open_incidents": incidents,
                "conflicts": others,
            }
        )
    return result
