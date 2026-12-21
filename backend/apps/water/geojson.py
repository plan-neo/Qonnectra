"""Fast GeoJSON for the utility maps (water, sewer).

The map asks for thousands of features at once. Serializing them one by one
(and transforming every geometry in Python) takes seconds; here PostGIS
writes the geometry as GeoJSON from the generated ``geom_3857`` column and
only a handful of flat properties are read, so a large network loads in a
fraction of the time.
"""

import json

from django.contrib.gis.db.models.functions import AsGeoJSON
from django.http import HttpResponse


def feature_collection(queryset, fields: dict[str, str], kind: str) -> HttpResponse:
    """GeoJSON FeatureCollection (EPSG:3857) of a queryset.

    Args:
        queryset: Features with a ``geom_3857`` column, already filtered.
        fields: Property name -> ORM lookup (e.g. ``"material_name": "material__material"``).
        kind: Value of the ``kind`` property, so the map knows the layer.

    Returns:
        HttpResponse: ``application/json`` body.
    """
    lookups = list(fields.values())
    rows = queryset.annotate(_geojson=AsGeoJSON("geom_3857", precision=2)).values(
        "uuid", "_geojson", *lookups
    )
    parts = []
    for row in rows:
        props = {name: row[lookup] for name, lookup in fields.items()}
        props["uuid"] = str(row["uuid"])
        props["kind"] = kind
        parts.append(
            '{"type":"Feature","id":"%s","geometry":%s,"properties":%s}'
            % (row["uuid"], row["_geojson"], json.dumps(props, default=str))
        )
    body = '{"type":"FeatureCollection","features":[' + ",".join(parts) + "]}"
    return HttpResponse(body, content_type="application/json")
