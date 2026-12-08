"""Publication d'une couche : version publique (champs retirés, positions généralisées),
carte web autonome, vue temporelle dans QGIS, export PostGIS et PMTiles.

La couche source n'est jamais modifiée : tout part d'une copie mémoire.
"""

import os
import secrets
import tempfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsDataSourceUri, QgsExpression, QgsFeature, QgsField, QgsGeometry, QgsGraduatedSymbolRenderer, QgsProject,
                       QgsProviderRegistry, QgsRenderContext, QgsSingleSymbolRenderer, QgsVectorFileWriter,
                       QgsVectorLayer, QgsVectorLayerExporter)
from qgis.PyQt.QtCore import QMetaType

from ..core import privacy as P
from .monitoring import _null, _pydt

WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
COUNT_FIELD = "kc_nombre"
DEFAULT_COLOR = "#1f6fb2"


class PublishError(Exception):
    pass


class TableExists(PublishError):
    pass


@dataclass
class FieldInfo:
    name: str
    qtype: str
    reason: str            # raison de le retirer par défaut (privacy.R_*), vide sinon
    is_date: bool


@dataclass
class PublicResult:
    layer: QgsVectorLayer
    kept: int              # entités publiées (points ou mailles)
    dropped: int           # soumissions retirées (mailles trop petites, géométrie absente)


def field_infos(layer: QgsVectorLayer, meta: Optional[dict] = None) -> List[FieldInfo]:
    cols = {c.get("name"): c for c in (meta or {}).get("columns") or []}
    out = []
    for f in layer.fields():
        c = cols.get(f.name(), {})
        qtype = c.get("qtype") or ""
        date_types = (QMetaType.Type.QDate, QMetaType.Type.QDateTime)
        is_date = f.type() in date_types or qtype in ("start", "end", "date", "datetime")
        out.append(FieldInfo(f.name(), qtype, P.classify_field(f.name(), qtype, bool(c.get("media"))), is_date))
    return out


def iso_day(value) -> Optional[str]:
    v = _pydt(value)
    if v is None:
        return None
    if hasattr(v, "date"):
        return v.date().isoformat() if hasattr(v, "hour") else v.isoformat()
    return str(v)[:10] or None


def _wgs84_point(geom: QgsGeometry, tr: QgsCoordinateTransform) -> Optional[Tuple[float, float]]:
    if geom is None or geom.isNull() or geom.isEmpty():
        return None
    g = QgsGeometry(geom if geom.type() == Qgis.GeometryType.Point else geom.pointOnSurface())
    g.transform(tr)
    pt = g.asMultiPoint()[0] if g.isMultipart() else g.asPoint()
    return pt.x(), pt.y()


def public_layer(layer: QgsVectorLayer, settings: P.PrivacySettings, name: str, rng=None) -> PublicResult:
    """Copie mémoire publiable de *layer* (EPSG:4326).

    Points : les positions suivent le mode choisi ; une ligne ou un polygone devient le point
    de sa surface, car sa forme exacte peut désigner un ménage. Mode agrégation : couche de
    mailles avec le nombre de soumissions (champ ``kc_nombre``) et aucun autre attribut.
    """
    tr = QgsCoordinateTransform(layer.crs(), WGS84, QgsProject.instance())
    rng = rng or secrets.SystemRandom()
    if settings.mode == P.MODE_AGGREGATE:
        pts, missing = [], 0
        for f in layer.getFeatures():
            p = _wgs84_point(f.geometry(), tr)
            if p is None:
                missing += 1
            else:
                pts.append(p)
        cells, dropped = P.aggregate(pts, settings.distance_m, settings.min_count)
        out = QgsVectorLayer("Polygon?crs=EPSG:4326", name, "memory")
        out.dataProvider().addAttributes([QgsField(COUNT_FIELD, QMetaType.Type.Int)])
        out.updateFields()
        feats = []
        for c in cells:
            x0, y0, x1, y1 = c.bounds
            nf = QgsFeature(out.fields())
            nf.setAttributes([c.count])
            nf.setGeometry(QgsGeometry.fromWkt(f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"))
            feats.append(nf)
        out.dataProvider().addFeatures(feats)
        out.updateExtents()
        return PublicResult(out, len(cells), dropped + missing)

    keep = [f for f in layer.fields() if f.name() not in settings.exclude]
    out = QgsVectorLayer("Point?crs=EPSG:4326", name, "memory")
    out.dataProvider().addAttributes([QgsField(f.name(), f.type(), f.typeName(), f.length(), f.precision())
                                      for f in keep])
    out.updateFields()
    idx = [layer.fields().indexFromName(f.name()) for f in keep]
    feats, missing = [], 0
    for f in layer.getFeatures():
        p = _wgs84_point(f.geometry(), tr)
        if p is None:
            missing += 1
            continue
        lon, lat = P.protect_point(p[0], p[1], settings, rng)
        nf = QgsFeature(out.fields())
        nf.setAttributes([f.attributes()[i] for i in idx])
        nf.setGeometry(QgsGeometry.fromWkt(f"POINT({lon} {lat})"))
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    out.updateExtents()
    return PublicResult(out, len(feats), missing)


# ----------------------------------------------------------------------
# carte web
def _colorizer(source: QgsVectorLayer, excluded: set):
    """Couleur de chaque entité selon le style QGIS de la couche source, et la légende.
    Si le style repose sur un champ retiré, couleur unique : la légende citerait ses valeurs."""
    renderer = source.renderer()
    attr = ""
    if isinstance(renderer, (QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer)):
        attr = renderer.classAttribute()
    used = set(QgsExpression(attr).referencedColumns()) | {attr} if attr else set()
    if renderer is None or used & set(excluded) or not attr:
        color = DEFAULT_COLOR
        if isinstance(renderer, QgsSingleSymbolRenderer) and renderer.symbol() is not None:
            color = renderer.symbol().color().name()
        return (lambda f: color), []
    renderer = renderer.clone()
    ctx = QgsRenderContext()
    renderer.startRender(ctx, source.fields())
    legend = []
    for it in renderer.legendSymbolItems():
        if it.symbol() is not None:
            legend.append([it.label(), it.symbol().color().name()])

    def color_of(f):
        sym = renderer.symbolForFeature(f, ctx)
        return sym.color().name() if sym is not None else "#bdbdbd"
    return color_of, legend


def _props(f: QgsFeature, names: List[str]) -> List[list]:
    out = []
    for n in names:
        v = f[n]
        if _null(v):
            v = ""
        elif hasattr(v, "toString") and not isinstance(v, str):
            v = v.toString("yyyy-MM-dd HH:mm") if hasattr(v, "time") else v.toString("yyyy-MM-dd")
        out.append([n, v if isinstance(v, (int, float, str)) else str(v)])
    return out


def webmap_layer(source: QgsVectorLayer, public: PublicResult, settings: P.PrivacySettings, name: str,
                 time_field: str = "", count_label: str = "") -> Dict:
    """Couche au format de core.webmap à partir de la couche publique. Les couleurs suivent
    le style de la couche source (même ordre d'entités) ; les dates viennent de *time_field*."""
    lyr = public.layer
    if settings.mode == P.MODE_AGGREGATE:
        counts = [f[COUNT_FIELD] for f in lyr.getFeatures()]
        top = max(counts) if counts else 1
        low = min(counts) if counts else settings.min_count
        span = max(1, top - low)
        feats = []
        for f in lyr.getFeatures():
            feats.append({"g": _geojson(f.geometry()), "p": [[count_label or COUNT_FIELD, f[COUNT_FIELD]]],
                          "c": _ramp((f[COUNT_FIELD] - low) / span), "t": None})
        # seuils sans doublon : une seule entrée quand toutes les mailles ont le même nombre
        steps = sorted({round(low + (top - low) * i / 4) for i in range(5)}) if counts else []
        legend = [[f">= {v}", _ramp((v - low) / span)] for v in steps]
        return {"name": name, "kind": "polygons", "time": False, "legend": legend, "features": feats}

    color_of, legend = _colorizer(source, settings.exclude)
    names = [f.name() for f in lyr.fields()]
    tr = QgsCoordinateTransform(source.crs(), WGS84, QgsProject.instance())
    # même filtre que public_layer : les deux listes gardent le même ordre
    src_feats = [f for f in source.getFeatures() if _wgs84_point(f.geometry(), tr) is not None]
    use_time = bool(time_field) and source.fields().indexFromName(time_field) >= 0
    feats = []
    for sf, pf in zip(src_feats, lyr.getFeatures()):
        feats.append({"g": _geojson(pf.geometry()), "p": _props(pf, names), "c": color_of(sf),
                      "t": iso_day(sf[time_field]) if use_time else None})
    return {"name": name, "kind": "points", "time": use_time, "legend": legend, "features": feats}


def zones_webmap_layer(zones: QgsVectorLayer, name: str, fields: Optional[List[str]] = None) -> Dict:
    """Couche de zones (couverture, limites) avec les couleurs de son style QGIS."""
    tr = QgsCoordinateTransform(zones.crs(), WGS84, QgsProject.instance())
    color_of, legend = _colorizer(zones, set())
    names = fields if fields is not None else [f.name() for f in zones.fields()]
    feats = []
    for f in zones.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(tr)
        feats.append({"g": _geojson(g), "p": _props(f, names), "c": color_of(f), "t": None})
    return {"name": name, "kind": "polygons", "time": False, "legend": legend, "features": feats}


def _geojson(g: QgsGeometry) -> Dict:
    import json
    return json.loads(g.asJson(6))


def _ramp(t: float) -> str:
    """Jaune pâle -> bleu foncé (lisible en daltonisme)."""
    stops = [(255, 255, 204), (161, 218, 180), (65, 182, 196), (44, 127, 184), (37, 52, 148)]
    t = min(1.0, max(0.0, t)) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    a, b, k = stops[i], stops[i + 1], t - i
    return "#%02x%02x%02x" % tuple(round(a[j] + (b[j] - a[j]) * k) for j in range(3))


# ----------------------------------------------------------------------
# vue temporelle dans QGIS
def enable_temporal(layer: QgsVectorLayer, field_name: str) -> bool:
    """Active les propriétés temporelles de la couche (instant = *field_name*, cumul des
    entités) pour le contrôleur temporel de QGIS. Renvoie False si le champ manque."""
    idx = layer.fields().indexFromName(field_name)
    if idx < 0:
        return False
    props = layer.temporalProperties()
    ftype = layer.fields().at(idx).type()
    if ftype in (QMetaType.Type.QDate, QMetaType.Type.QDateTime):
        props.setMode(Qgis.VectorTemporalMode.FeatureDateTimeInstantFromField)
        props.setStartField(field_name)
    else:                                  # date écrite en texte
        expr = f'to_datetime("{field_name}")'
        props.setMode(Qgis.VectorTemporalMode.FeatureDateTimeStartAndEndFromExpressions)
        props.setStartExpression(expr)
        props.setEndExpression(expr)
    props.setAccumulateFeatures(True)
    props.setIsActive(True)
    layer.triggerRepaint()
    return True


def disable_temporal(layer: QgsVectorLayer):
    layer.temporalProperties().setIsActive(False)
    layer.triggerRepaint()


# ----------------------------------------------------------------------
# PostGIS
def postgres_connections() -> List[str]:
    md = QgsProviderRegistry.instance().providerMetadata("postgres")
    return sorted(md.connections().keys()) if md else []


def export_postgis(layer: QgsVectorLayer, connection: str, schema: str, table: str, overwrite: bool = False) -> int:
    """Copie *layer* dans une table PostGIS. Lève TableExists si la table existe et que
    *overwrite* est faux. Renvoie le nombre d'entités écrites."""
    md = QgsProviderRegistry.instance().providerMetadata("postgres")
    if md is None:
        raise PublishError("postgres provider missing")
    conn = md.findConnection(connection)
    if conn is None:
        raise PublishError(f"PostGIS connection not found: {connection}")
    schema = schema or "public"
    if conn.tableExists(schema, table) and not overwrite:
        raise TableExists(f"{schema}.{table}")
    uri = QgsDataSourceUri(conn.uri())
    uri.setSchema(schema)
    uri.setTable(table)
    uri.setGeometryColumn("geom")
    uri.setKeyColumn("id")
    err, msg = QgsVectorLayerExporter.exportLayer(layer, uri.uri(False), "postgres", layer.crs(), False,
                                                  {"overwrite": bool(overwrite)})
    if err != Qgis.VectorExportResult.Success:
        raise PublishError(msg or str(err))
    return layer.featureCount()


# ----------------------------------------------------------------------
# PMTiles (pilote GDAL, GDAL 3.8 ou plus)
def pmtiles_available() -> bool:
    try:
        from osgeo import ogr
    except ImportError:
        return False
    return ogr.GetDriverByName("PMTiles") is not None


def export_pmtiles(layer: QgsVectorLayer, path: str, layer_name: str, minzoom: int = 0, maxzoom: int = 14) -> str:
    """Écrit *layer* en tuiles vectorielles PMTiles (une couche *layer_name*). Le fichier
    existant est remplacé : la confirmation se fait avant l'appel."""
    from osgeo import gdal
    if not pmtiles_available():
        raise PublishError("GDAL PMTiles driver missing (GDAL 3.8+)")
    tmpdir = tempfile.mkdtemp(prefix="kc_pmtiles_")
    src = os.path.join(tmpdir, "source.gpkg")
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = "data"
    err = QgsVectorFileWriter.writeAsVectorFormatV3(layer, src, QgsProject.instance().transformContext(), opts)
    if err[0] != QgsVectorFileWriter.WriterError.NoError:
        raise PublishError(err[1])
    if os.path.exists(path):
        os.remove(path)
    gdal.UseExceptions()
    ds = gdal.VectorTranslate(path, src, format="PMTiles", layers=["data"], layerName=layer_name,
                              datasetCreationOptions=[f"MINZOOM={int(minzoom)}", f"MAXZOOM={int(maxzoom)}",
                                                      f"NAME={layer_name}"])
    if ds is None:
        raise PublishError("PMTiles export failed")
    ds = None
    try:
        os.remove(src)
        os.rmdir(tmpdir)
    except OSError:
        pass
    return path
