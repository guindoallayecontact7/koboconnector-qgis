"""Suivi de collecte dans QGIS : styles de la couche importée, couche des soumissions
signalées par le contrôle qualité, couche de couverture par zone.

Les couches produites sont des couches mémoire : elles ne modifient ni le GeoPackage
importé ni ses empreintes de synchronisation. QGIS propose de les enregistrer à la
fermeture du projet.
"""

from typing import Dict, List, Optional, Set

from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsFeature, QgsField, QgsGeometry, QgsGraduatedSymbolRenderer, QgsProject,
                       QgsRendererCategory, QgsRendererRange, QgsSpatialIndex, QgsSymbol, QgsVectorLayer)
from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor

from ..core import quality as Q
from ..core.import_engine import parse_datetime
from ..utils.converters import ConversionError, parse_geo

WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")

STYLE_AGENT, STYLE_VALIDATION, STYLE_DATE = "agent", "validation", "date"

# palette qualitative lisible sur fond de carte (12 teintes, réutilisées au-delà)
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b",
           "#e377c2", "#7f7f7f", "#bcbd22", "#17becf", "#393b79", "#ad494a"]
VALIDATION_COLORS = {"Approved": "#2ca02c", "Not approved": "#d62728", "On hold": "#ff9f1c"}
ISSUE_COLORS = {Q.GPS_MISSING: "#7f7f7f", Q.GPS_ACCURACY: "#ff9f1c", Q.TOO_SHORT: "#d62728",
                Q.TOO_LONG: "#9467bd", Q.DUPLICATE: "#1f77b4", Q.OUTSIDE: "#000000"}
COVERAGE_CLASSES = [(0, 25, "#d7191c"), (25, 50, "#fdae61"), (50, 75, "#ffffbf"), (75, 100, "#a6d96a"),
                    (100, 1e9, "#1a9641")]


def _null(v) -> bool:
    return v is None or (hasattr(v, "isNull") and v.isNull())


def _pydt(v):
    if _null(v):
        return None
    if hasattr(v, "toPyDateTime"):
        return v.toPyDateTime()
    if isinstance(v, str):                 # colonne texte (start/end hors formulaire)
        try:
            return parse_datetime(v)
        except ValueError:
            return None
    return v


def _field_for(meta: dict, qtype: str = "", key: str = "") -> Optional[str]:
    for c in meta.get("columns") or []:
        if (qtype and c.get("qtype") == qtype) or (key and c.get("key") == key):
            return c.get("name")
    return None


def _symbol(layer: QgsVectorLayer, color: str) -> QgsSymbol:
    sym = QgsSymbol.defaultSymbol(layer.geometryType())
    sym.setColor(QColor(color))
    if layer.geometryType() == Qgis.GeometryType.Point:
        sym.setSize(2.8)
    return sym


def records_from_layer(layer: QgsVectorLayer, meta: dict) -> List[Q.Record]:
    """Lit une couche importée par KoboConnector et prépare les enregistrements du contrôle."""
    names = {f.name() for f in layer.fields()}
    # questions de type start/end ; à défaut, colonnes « start » / « end » présentes dans les données
    start_f = _field_for(meta, qtype="start") or _field_for(meta, key="start")
    end_f = _field_for(meta, qtype="end") or _field_for(meta, key="end")
    geo_key = meta.get("geom_key") or ""
    acc_f = _field_for(meta, key=geo_key) if geo_key and geo_key != "_geolocation" else None
    tr = QgsCoordinateTransform(layer.crs(), WGS84, QgsProject.instance())
    out = []
    for f in layer.getFeatures():
        kid = f["kobo_id"] if "kobo_id" in names else None
        if _null(kid):
            continue
        r = Q.Record(int(kid), str(f["submitted_by"]) if "submitted_by" in names and not _null(f["submitted_by"]) else "")
        g = f.geometry()
        if g is not None and not g.isNull() and not g.isEmpty():
            p = g if g.type() == Qgis.GeometryType.Point else g.pointOnSurface()
            p = QgsGeometry(p)
            p.transform(tr)
            pt = p.asMultiPoint()[0] if p.isMultipart() else p.asPoint()
            r.lon, r.lat = pt.x(), pt.y()
        if acc_f and acc_f in names and not _null(f[acc_f]):
            try:
                accs = [a for (_la, _lo, _al, a) in parse_geo(str(f[acc_f])) if a > 0]
                r.accuracy_m = max(accs) if accs else None
            except ConversionError:
                r.accuracy_m = None
        if start_f in names:
            r.start = _pydt(f[start_f])
        if end_f in names:
            r.end = _pydt(f[end_f])
        out.append(r)
    return out


def outside_ids(records: List[Q.Record], area_layer: QgsVectorLayer) -> Set[int]:
    """Soumissions dont la position n'est dans aucun polygone de la zone d'étude."""
    tr = QgsCoordinateTransform(area_layer.crs(), WGS84, QgsProject.instance())
    parts = []
    for f in area_layer.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(tr)
        parts.append(g)
    if not parts:
        return set()
    area = QgsGeometry.unaryUnion(parts)
    engine = QgsGeometry.createGeometryEngine(area.constGet())
    engine.prepareGeometry()
    out = set()
    for r in records:
        if r.lon is None or r.lat is None:
            continue
        if not engine.intersects(QgsGeometry.fromWkt(f"POINT({r.lon} {r.lat})").constGet()):
            out.add(r.kobo_id)
    return out


def style_layer(layer: QgsVectorLayer, mode: str, empty_label: str = "") -> int:
    """Colore la couche importée par agent, statut de validation ou jour de soumission.
    Renvoie le nombre de catégories."""
    if mode == STYLE_AGENT:
        expr = '"submitted_by"'
    elif mode == STYLE_VALIDATION:
        expr = '"validation"'
    else:
        expr = "format_date(\"submitted_at\", 'yyyy-MM-dd')"
    idx = layer.fields().indexFromName("submitted_at" if mode == STYLE_DATE else expr.strip('"'))
    if idx < 0:
        return 0
    values = set()
    for f in layer.getFeatures():
        v = f[idx]
        if _null(v):
            values.add(None)
        elif mode == STYLE_DATE:
            values.add(_pydt(v).date().isoformat() if hasattr(_pydt(v), "date") else str(v)[:10])
        else:
            values.add(str(v))
    ordered = sorted(v for v in values if v is not None)
    cats = []
    for i, v in enumerate(ordered):
        if mode == STYLE_VALIDATION:
            color = VALIDATION_COLORS.get(v, PALETTE[i % len(PALETTE)])
        elif mode == STYLE_DATE:
            t = i / max(1, len(ordered) - 1)       # du plus ancien (clair) au plus récent (foncé)
            color = QColor.fromHsvF(0.58, 0.25 + 0.7 * t, 0.95 - 0.45 * t).name()
        else:
            color = PALETTE[i % len(PALETTE)]
        cats.append(QgsRendererCategory(v, _symbol(layer, color), v))
    if None in values:
        cats.append(QgsRendererCategory(None, _symbol(layer, "#bdbdbd"), empty_label))
    layer.setRenderer(QgsCategorizedSymbolRenderer(expr, cats))
    layer.triggerRepaint()
    return len(cats)


def qc_layer(records: List[Q.Record], report: Q.QcReport, name: str, labels: Dict[str, str]) -> QgsVectorLayer:
    """Couche mémoire des soumissions signalées (celles qui ont une position)."""
    lyr = QgsVectorLayer("Point?crs=EPSG:4326", name, "memory")
    pr = lyr.dataProvider()
    pr.addAttributes([QgsField("kobo_id", QMetaType.Type.LongLong), QgsField("agent", QMetaType.Type.QString),
                      QgsField("probleme", QMetaType.Type.QString), QgsField("problemes", QMetaType.Type.QString),
                      QgsField("nb_problemes", QMetaType.Type.Int), QgsField("precision_m", QMetaType.Type.Double),
                      QgsField("duree_min", QMetaType.Type.Double), QgsField("proche_de", QMetaType.Type.QString)])
    lyr.updateFields()
    feats = []
    for r in records:
        codes = report.issues.get(r.kobo_id)
        if not codes or r.lon is None:
            continue
        f = QgsFeature(lyr.fields())
        d = r.duration_min
        f.setAttributes([r.kobo_id, r.agent, labels.get(codes[0], codes[0]),
                         ", ".join(labels.get(c, c) for c in codes), len(codes),
                         r.accuracy_m, None if d is None else round(d, 1),
                         ", ".join(str(k) for k in report.duplicate_of.get(r.kobo_id, [])) or None])
        f.setGeometry(QgsGeometry.fromWkt(f"POINT({r.lon} {r.lat})"))
        feats.append(f)
    pr.addFeatures(feats)
    lyr.updateExtents()
    cats = []
    main = {codes[0] for codes in report.issues.values()}   # la couleur suit le premier problème
    for code in Q.ISSUES:
        if code in main:
            sym = _symbol(lyr, ISSUE_COLORS[code])
            sym.setSize(4.0)
            cats.append(QgsRendererCategory(labels.get(code, code), sym, labels.get(code, code)))
    lyr.setRenderer(QgsCategorizedSymbolRenderer("probleme", cats))
    return lyr


def coverage_layer(points: QgsVectorLayer, zones: QgsVectorLayer, name: str, target_field: str = "",
                   labels: Optional[Dict[str, str]] = None) -> QgsVectorLayer:
    """Copie mémoire des zones avec le nombre de soumissions, l'objectif et le taux (%)."""
    labels = labels or {}
    geom_name = {Qgis.GeometryType.Polygon: "MultiPolygon", Qgis.GeometryType.Line: "MultiLineString"}.get(
        zones.geometryType(), "MultiPolygon")
    lyr = QgsVectorLayer(f"{geom_name}?crs={zones.crs().authid() or 'EPSG:4326'}", name, "memory")
    pr = lyr.dataProvider()
    fields = [QgsField(f.name(), f.type(), f.typeName(), f.length(), f.precision()) for f in zones.fields()]
    pr.addAttributes(fields + [QgsField("kc_soumissions", QMetaType.Type.Int),
                               QgsField("kc_objectif", QMetaType.Type.Double),
                               QgsField("kc_taux_pct", QMetaType.Type.Double)])
    lyr.updateFields()
    tr = QgsCoordinateTransform(points.crs(), zones.crs(), QgsProject.instance())
    pts: Dict[int, QgsGeometry] = {}
    index = QgsSpatialIndex()
    for f in points.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        if g.type() != Qgis.GeometryType.Point:
            g = g.pointOnSurface()
        g.transform(tr)
        pts[f.id()] = g
        nf = QgsFeature(f.id())
        nf.setGeometry(g)
        index.addFeature(nf)
    t_idx = zones.fields().indexFromName(target_field) if target_field else -1
    out, max_n = [], 0
    for z in zones.getFeatures():
        zg = z.geometry()
        n = 0
        if zg is not None and not zg.isNull():
            engine = QgsGeometry.createGeometryEngine(zg.constGet())
            engine.prepareGeometry()
            n = sum(1 for fid in index.intersects(zg.boundingBox()) if engine.intersects(pts[fid].constGet()))
        target = z[t_idx] if t_idx >= 0 else None
        target = None if _null(target) else target
        rate = Q.coverage_rate(n, target)
        nf = QgsFeature(lyr.fields())
        nf.setAttributes(list(z.attributes()) + [n, float(target) if rate is not None else None, rate])
        if zg is not None and not zg.isNull():
            g = QgsGeometry(zg)
            g.convertToMultiType()
            nf.setGeometry(g)
        out.append(nf)
        max_n = max(max_n, n)
    pr.addFeatures(out)
    lyr.updateExtents()
    ranges = []
    if t_idx >= 0:
        for lo, hi, color in COVERAGE_CLASSES:
            text = labels.get("over", ">= 100 %") if hi > 1000 else f"{lo}-{hi} %"
            ranges.append(QgsRendererRange(lo, hi, _symbol(lyr, color), text))
        attr = "kc_taux_pct"
    else:
        step = max(1, -(-max_n // 5))
        for i in range(5):
            lo, hi = i * step, (i + 1) * step
            t = i / 4
            color = QColor.fromHsvF(0.33, 0.15 + 0.8 * t, 0.95 - 0.4 * t).name()
            ranges.append(QgsRendererRange(lo, hi, _symbol(lyr, color), f"{lo}-{hi}"))
        attr = "kc_soumissions"
    lyr.setRenderer(QgsGraduatedSymbolRenderer(attr, ranges))
    lyr.setOpacity(0.6)                    # laisse voir le fond de carte et les points
    return lyr
