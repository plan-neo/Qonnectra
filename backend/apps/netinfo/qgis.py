"""QGIS style (QML), layer definition (QLR) and project (QGS) files.

The export writes one GeoJSON file per layer. These helpers describe how a
layer looks with a small dictionary ("spec") and turn it into the XML QGIS
reads:

* ``renderer``: ``{"type": "single", "symbol": S}`` or
  ``{"type": "categorized", "attr": field-or-expression,
  "categories": [(value, label, S), ...], "default": S}``
* symbol ``S``: ``{"kind": "line", "layers": [{"color", "width", "dash"}]}``,
  ``{"kind": "marker", "shape", "color", "size", "outline", "outline_width"}``
  or ``{"kind": "fill", "color", "alpha", "outline", "outline_width"}``;
  a line layer may take its colour from a field (``"color_field"``)
* ``label``: field name, max scale and font size, or ``None``

Sizes are millimetres. Files refer to each other with relative paths, so the
unpacked folder can be moved or shared as a whole.
"""

from __future__ import annotations

import uuid
from xml.sax.saxutils import escape, quoteattr

QGIS_VERSION = "3.34.0-Prizren"
PX_TO_MM = 0.26  # one screen pixel at 96 dpi

GEOMETRY = {
    "point": ("Point", "MultiPoint"),
    "line": ("Line", "MultiLineString"),
    "polygon": ("Polygon", "MultiPolygon"),
}


def rgba(color: str, alpha: float = 1.0) -> str:
    """``#rrggbb`` as QGIS ``r,g,b,a``."""
    c = (color or "#888888").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        r, g, b = 136, 136, 136
    return f"{r},{g},{b},{round(alpha * 255)}"


def _opt(name: str, value) -> str:
    return (
        f'<Option type="QString" name={quoteattr(name)} value={quoteattr(str(value))}/>'
    )


def _data_defined(prop: str, field: str) -> str:
    return (
        '<data_defined_properties><Option type="Map">'
        '<Option type="QString" name="name" value=""/>'
        '<Option type="Map" name="properties">'
        f'<Option type="Map" name={quoteattr(prop)}>'
        '<Option type="bool" name="active" value="true"/>'
        f'<Option type="QString" name="field" value={quoteattr(field)}/>'
        '<Option type="int" name="type" value="2"/>'
        "</Option></Option>"
        '<Option type="QString" name="type" value="collection"/>'
        "</Option></data_defined_properties>"
    )


def _line_layer(layer: dict) -> str:
    dash = layer.get("dash")
    opts = [
        _opt(
            "line_color", rgba(layer.get("color", "#888888"), layer.get("alpha", 1.0))
        ),
        _opt("line_width", round(layer.get("width", 0.5), 3)),
        _opt("line_width_unit", "MM"),
        _opt("line_style", "solid"),
        _opt("capstyle", "round"),
        _opt("joinstyle", "round"),
        _opt("offset", layer.get("offset", 0)),
        _opt("offset_unit", "MM"),
        _opt("use_custom_dash", "1" if dash else "0"),
        _opt("customdash", ";".join(str(v) for v in dash) if dash else "5;2"),
        _opt("customdash_unit", "MM"),
    ]
    dd = (
        _data_defined("outlineColor", layer["color_field"])
        if layer.get("color_field")
        else ""
    )
    return (
        '<layer class="SimpleLine" enabled="1" locked="0" pass="0">'
        f'<Option type="Map">{"".join(opts)}</Option>{dd}</layer>'
    )


def _marker_layer(sym: dict) -> str:
    opts = [
        _opt("name", sym.get("shape", "circle")),
        _opt("color", rgba(sym.get("color", "#888888"))),
        _opt("outline_color", rgba(sym.get("outline", "#ffffff"))),
        _opt("outline_width", sym.get("outline_width", 0.3)),
        _opt("outline_width_unit", "MM"),
        _opt("outline_style", "solid"),
        _opt("size", round(sym.get("size", 2.0), 3)),
        _opt("size_unit", "MM"),
        _opt("angle", sym.get("angle", 0)),
        _opt("joinstyle", "miter"),
        _opt("scale_method", "diameter"),
    ]
    return (
        '<layer class="SimpleMarker" enabled="1" locked="0" pass="0">'
        f'<Option type="Map">{"".join(opts)}</Option></layer>'
    )


def _fill_layer(sym: dict) -> str:
    opts = [
        _opt("color", rgba(sym.get("color", "#888888"), sym.get("alpha", 0.25))),
        _opt("outline_color", rgba(sym.get("outline", sym.get("color", "#888888")))),
        _opt("outline_width", sym.get("outline_width", 0.5)),
        _opt("outline_width_unit", "MM"),
        _opt("outline_style", "dash" if sym.get("dash") else "solid"),
        _opt("style", "no" if sym.get("alpha", 0.25) == 0 else "solid"),
        _opt("joinstyle", "round"),
    ]
    return (
        '<layer class="SimpleFill" enabled="1" locked="0" pass="0">'
        f'<Option type="Map">{"".join(opts)}</Option></layer>'
    )


def symbol_xml(sym: dict, name: str) -> str:
    """One ``<symbol>`` element."""
    kind = sym["kind"]
    if kind == "line":
        inner = "".join(_line_layer(layer) for layer in sym["layers"])
    elif kind == "marker":
        inner = _marker_layer(sym)
    else:
        inner = _fill_layer(sym)
    return (
        f'<symbol type="{kind}" name={quoteattr(name)} alpha="1" clip_to_extent="1" '
        f'force_rhr="0" frame_rate="10" is_animated="0">{inner}</symbol>'
    )


def renderer_xml(spec: dict) -> str:
    """``<renderer-v2>`` of a layer."""
    if spec["type"] == "single":
        return (
            '<renderer-v2 type="singleSymbol" symbollevels="0" enableorderby="0" '
            'forceraster="0" referencescale="-1"><symbols>'
            f"{symbol_xml(spec['symbol'], '0')}</symbols></renderer-v2>"
        )
    cats, syms = [], []
    for i, (value, label, sym) in enumerate(spec["categories"]):
        cats.append(
            f"<category value={quoteattr(str(value))} label={quoteattr(str(label))} "
            f'symbol="{i}" render="true" type="string"/>'
        )
        syms.append(symbol_xml(sym, str(i)))
    default = spec.get("default")
    if default is not None:
        idx = len(cats)
        cats.append(
            f'<category value="" label="Sonstige" symbol="{idx}" render="true" type="string"/>'
        )
        syms.append(symbol_xml(default, str(idx)))
    return (
        f'<renderer-v2 type="categorizedSymbol" attr={quoteattr(spec["attr"])} '
        'symbollevels="0" enableorderby="0" forceraster="0" referencescale="-1">'
        f"<categories>{''.join(cats)}</categories><symbols>{''.join(syms)}</symbols>"
        "</renderer-v2>"
    )


def labeling_xml(label: dict | None, geometry: str) -> str:
    """Simple labelling of one field, shown when zoomed in beyond ``max_scale``."""
    if not label:
        return ""
    placement = {"point": 1, "line": 2, "polygon": 1}[geometry]
    return (
        '<labeling type="simple"><settings calloutType="simple">'
        f'<text-style fieldName={quoteattr(label["field"])} isExpression="0" '
        f'fontSize="{label.get("size", 7)}" fontSizeUnit="Point" fontFamily="Arial" '
        'textColor="15,23,42,255" textOpacity="1" fontWeight="50" namedStyle="Regular">'
        '<text-buffer bufferDraw="1" bufferSize="0.7" bufferSizeUnits="MM" '
        'bufferColor="255,255,255,255" bufferOpacity="1" bufferJoinStyle="128"/>'
        "</text-style>"
        '<text-format wrapChar="" multilineAlign="0" autoWrapLength="0"/>'
        f'<placement placement="{placement}" dist="1" distUnits="MM" offsetType="0" '
        'quadOffset="4" repeatDistance="0" priority="5" overrunDistance="0"/>'
        f'<rendering scaleVisibility="1" scaleMin="0" scaleMax="{label.get("max_scale", 2500)}" '
        'obstacle="1" displayAll="0" upsidedownLabels="0" mergeLines="0" '
        'labelPerPart="0" minFeatureSize="0" limitNumLabels="0" maxNumLabels="2000"/>'
        "</settings></labeling>"
    )


def aliases_xml(aliases: dict[str, str]) -> str:
    """Readable field names (aliases) shown in QGIS forms and the attribute table."""
    if not aliases:
        return ""
    items = "".join(
        f'<alias field={quoteattr(f)} index="{i}" name={quoteattr(a)}/>'
        for i, (f, a) in enumerate(aliases.items())
    )
    return f"<aliases>{items}</aliases>"


def style_body(layer: dict) -> str:
    """Renderer, labelling and aliases of a layer (shared by QML, QLR and QGS)."""
    return (
        renderer_xml(layer["renderer"])
        + labeling_xml(layer.get("label"), layer["geometry"])
        + aliases_xml(layer.get("aliases", {}))
    )


def qml(layer: dict) -> str:
    """Standalone style file (.qml) for one layer."""
    geom_type = {"point": 0, "line": 1, "polygon": 2}[layer["geometry"]]
    labels = "1" if layer.get("label") else "0"
    return (
        "<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
        f'<qgis version="{QGIS_VERSION}" styleCategories="Symbology|Labeling|Fields" '
        f'labelsEnabled="{labels}">\n'
        f"{style_body(layer)}\n<layerGeometryType>{geom_type}</layerGeometryType>\n</qgis>\n"
    )


def srs_xml(srid: int, wkt: str, proj4: str, description: str) -> str:
    """``<srs>`` block of a layer or project."""
    return (
        '<spatialrefsys nativeFormat="Wkt">'
        f"<wkt>{escape(wkt)}</wkt><proj4>{escape(proj4)}</proj4>"
        f"<srsid>0</srsid><srid>{srid}</srid><authid>EPSG:{srid}</authid>"
        f"<description>{escape(description)}</description>"
        "<projectionacronym>utm</projectionacronym><ellipsoidacronym>EPSG:7019</ellipsoidacronym>"
        "<geographicflag>false</geographicflag></spatialrefsys>"
    )


def maplayer_xml(layer: dict, source: str, srs: str) -> str:
    """``<maplayer>`` element of a GeoJSON layer."""
    geometry, _ = GEOMETRY[layer["geometry"]]
    labels = "1" if layer.get("label") else "0"
    return (
        f'<maplayer type="vector" geometry="{geometry}" hasScaleBasedVisibilityFlag="0" '
        f'labelsEnabled="{labels}" minScale="100000000" maxScale="0" readOnly="0" '
        'refreshOnNotifyEnabled="0" autoRefreshMode="Disabled" simplifyDrawingHints="1" '
        'simplifyLocal="1" simplifyAlgorithm="0" simplifyMaxScale="1" simplifyDrawingTol="1" '
        'symbologyReferenceScale="-1" styleCategories="AllStyleCategories">'
        f"<id>{escape(layer['id'])}</id>"
        f"<datasource>{escape(source)}</datasource>"
        f"<layername>{escape(layer['title'])}</layername>"
        f"<srs>{srs}</srs>"
        '<provider encoding="UTF-8">ogr</provider>'
        f"{style_body(layer)}"
        "</maplayer>"
    )


def tree_layer_xml(layer: dict, source: str) -> str:
    return (
        f"<layer-tree-layer id={quoteattr(layer['id'])} name={quoteattr(layer['title'])} "
        f'source={quoteattr(source)} providerKey="ogr" checked="Qt::Checked" '
        'expanded="0" legend_exp="" patch_size="-1,-1" legend_split_behavior="0">'
        "<customproperties/></layer-tree-layer>"
    )


def qlr(group_title: str, layers: list[dict], srs: str) -> str:
    """Layer definition file (.qlr) of one network: a group with its layers and styles.

    The paths are relative to the .qlr file, which lies next to the GeoJSON files.
    """
    tree = "".join(tree_layer_xml(layer, f"./{layer['file']}") for layer in layers)
    maps = "".join(maplayer_xml(layer, f"./{layer['file']}", srs) for layer in layers)
    return (
        "<!DOCTYPE qgis-layer-definition>\n"
        "<qlr>"
        f'<layer-tree-group name={quoteattr(group_title)} checked="Qt::Checked" '
        f'expanded="1" groupLayer=""><customproperties/>{tree}</layer-tree-group>'
        f"<maplayers>{maps}</maplayers>"
        "</qlr>\n"
    )


OSM_SRS = (
    '<spatialrefsys nativeFormat="Wkt"><proj4>+proj=merc +a=6378137 +b=6378137 '
    "+lat_ts=0 +lon_0=0 +x_0=0 +y_0=0 +k=1 +units=m +nadgrids=@null +wktext +no_defs</proj4>"
    "<srsid>3857</srsid><srid>3857</srid><authid>EPSG:3857</authid>"
    "<description>WGS 84 / Pseudo-Mercator</description><projectionacronym>merc</projectionacronym>"
    "<ellipsoidacronym>EPSG:7030</ellipsoidacronym><geographicflag>false</geographicflag>"
    "</spatialrefsys>"
)


def qgs(
    title: str,
    groups: list[tuple[str, list[dict]]],
    extent: tuple[float, float, float, float] | None,
    srs: str,
    top_layers: list[dict] = (),
) -> str:
    """QGIS project (.qgs) with all layers in groups, a base map and the right extent.

    ``groups`` are (title, layers) with paths relative to the project file
    (``layer['path']``); ``top_layers`` (e.g. the requested area) come first.
    """
    osm_id = f"OpenStreetMap_{uuid.uuid4().hex[:8]}"
    tree = "".join(tree_layer_xml(layer, layer["path"]) for layer in top_layers)
    maps = "".join(maplayer_xml(layer, layer["path"], srs) for layer in top_layers)
    for group_title, layers in groups:
        tree += (
            f'<layer-tree-group name={quoteattr(group_title)} checked="Qt::Checked" '
            'expanded="1" groupLayer=""><customproperties/>'
            + "".join(tree_layer_xml(layer, layer["path"]) for layer in layers)
            + "</layer-tree-group>"
        )
        maps += "".join(maplayer_xml(layer, layer["path"], srs) for layer in layers)
    osm_source = "type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&zmax=19&zmin=0"
    tree += (
        f'<layer-tree-layer id="{osm_id}" name="OpenStreetMap" source={quoteattr(osm_source)} '
        'providerKey="wms" checked="Qt::Checked" expanded="0"><customproperties/></layer-tree-layer>'
    )
    maps += (
        '<maplayer type="raster" hasScaleBasedVisibilityFlag="0" autoRefreshMode="Disabled" '
        'minScale="1e+08" maxScale="0" styleCategories="AllStyleCategories">'
        f"<id>{osm_id}</id><datasource>{escape(osm_source)}</datasource>"
        f"<layername>OpenStreetMap</layername><srs>{OSM_SRS}</srs>"
        "<provider>wms</provider>"
        '<pipe><rasterrenderer type="singlebandcolordata" band="1" opacity="0.6" '
        'alphaBand="-1" nodataColor=""><rasterTransparency/></rasterrenderer>'
        '<brightnesscontrast brightness="0" contrast="0" gamma="1"/>'
        '<huesaturation saturation="-60" grayscaleMode="0" colorizeOn="0"/></pipe>'
        "</maplayer>"
    )
    xmin, ymin, xmax, ymax = extent or (0, 0, 1, 1)
    pad = max((xmax - xmin), (ymax - ymin)) * 0.05 + 20
    return (
        "<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
        f'<qgis projectname={quoteattr(title)} version="{QGIS_VERSION}">'
        '<homePath path=""/>'
        f"<title>{escape(title)}</title>"
        '<transaction mode="Disabled"/>'
        f"<projectCrs>{srs}</projectCrs>"
        f"<layer-tree-group><customproperties/>{tree}</layer-tree-group>"
        '<mapcanvas name="theMapCanvas" annotationsVisible="1"><units>meters</units>'
        f"<extent><xmin>{xmin - pad}</xmin><ymin>{ymin - pad}</ymin>"
        f"<xmax>{xmax + pad}</xmax><ymax>{ymax + pad}</ymax></extent>"
        f"<rotation>0</rotation><destinationsrs>{srs}</destinationsrs>"
        "<rendermaptile>0</rendermaptile></mapcanvas>"
        f"<projectlayers>{maps}</projectlayers>"
        '<properties><Paths><Absolute type="bool">false</Absolute></Paths>'
        '<SpatialRefSys><ProjectionsEnabled type="int">1</ProjectionsEnabled></SpatialRefSys>'
        '<Measure><Ellipsoid type="QString">EPSG:7019</Ellipsoid></Measure>'
        "</properties>"
        "</qgis>\n"
    )
