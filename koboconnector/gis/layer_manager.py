"""Couches vectorielles QGIS : description, sélection des entités, préparation des
enregistrements pour la validation et l'envoi.

Sécurité des fils d'exécution : la requête et la ``QgsVectorLayerFeatureSource`` sont
créées dans le fil principal (``prepare_source``) ; seul le parcours des entités se fait
dans la tâche d'arrière-plan, comme le recommande la documentation PyQGIS.
"""

from dataclasses import dataclass, field
from typing import Iterator, List, Optional

from qgis.core import (Qgis, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsExpression,
                       QgsFeatureRequest, QgsGeometry, QgsProject, QgsVectorLayer,
                       QgsVectorLayerFeatureSource, QgsWkbTypes)
from qgis.PyQt.QtCore import QMetaType

from ..core.mapping_engine import (F_BOOL, F_DATE, F_DATETIME, F_DEC, F_INT, F_OTHER, F_TEXT, F_TIME,
                                   LayerField)
from ..core.validation import FeatureRecord, GeometryInfo

WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
MODE_ALL, MODE_SELECTED, MODE_EXPRESSION = "all", "selected", "expression"


@dataclass
class LayerInfo:
    id: str
    name: str
    provider: str
    storage: str
    geom_kind: str
    multipart: bool
    crs: str
    crs_name: str
    feature_count: int
    selected_count: int
    fields: List[LayerField] = field(default_factory=list)
    source: str = ""


def field_family(f) -> str:
    t = f.type()
    name = (f.typeName() or "").lower()
    ints = {QMetaType.Type.Int, QMetaType.Type.LongLong, QMetaType.Type.UInt, QMetaType.Type.ULongLong}
    if t in ints:
        return F_INT
    if t == QMetaType.Type.Double:
        return F_DEC
    if t == QMetaType.Type.Bool:
        return F_BOOL
    if t == QMetaType.Type.QDate:
        return F_DATE
    if t == QMetaType.Type.QDateTime:
        return F_DATETIME
    if t == QMetaType.Type.QTime:
        return F_TIME
    if t == QMetaType.Type.QString or "char" in name or "text" in name:
        return F_TEXT
    return F_OTHER


def geom_kind(layer: QgsVectorLayer) -> str:
    if not layer.isSpatial():
        return "none"
    gt = QgsWkbTypes.geometryType(layer.wkbType())
    if gt == Qgis.GeometryType.Point:
        return "point"
    if gt == Qgis.GeometryType.Line:
        return "line"
    if gt == Qgis.GeometryType.Polygon:
        return "polygon"
    return "none"


def vector_layers(project: Optional[QgsProject] = None) -> List[QgsVectorLayer]:
    project = project or QgsProject.instance()
    out = [lyr for lyr in project.mapLayers().values()
           if lyr.type() == Qgis.LayerType.Vector and lyr.isValid()]
    return sorted(out, key=lambda lyr: lyr.name().lower())


def describe(layer: QgsVectorLayer) -> LayerInfo:
    crs = layer.crs()
    return LayerInfo(
        id=layer.id(), name=layer.name(), provider=layer.providerType(),
        storage=layer.storageType() if layer.dataProvider() else "",
        geom_kind=geom_kind(layer), multipart=QgsWkbTypes.isMultiType(layer.wkbType()),
        crs=crs.authid() if crs.isValid() else "", crs_name=crs.description() if crs.isValid() else "",
        feature_count=int(layer.featureCount()), selected_count=int(layer.selectedFeatureCount()),
        fields=[LayerField(f.name(), field_family(f), f.alias()) for f in layer.fields()],
        source=layer.publicSource())


def check_expression(layer: QgsVectorLayer, expression: str) -> Optional[str]:
    """Message d'erreur si l'expression de filtre est invalide, sinon None."""
    if not expression.strip():
        return None
    exp = QgsExpression(expression)
    if exp.hasParserError():
        return exp.parserErrorString()
    return None


@dataclass
class PreparedSource:
    source: QgsVectorLayerFeatureSource
    request: QgsFeatureRequest
    transform: Optional[QgsCoordinateTransform]
    field_names: List[str]
    count: int
    layer_name: str
    layer_source: str


def prepare_source(layer: QgsVectorLayer, mode: str = MODE_ALL, expression: str = "",
                   field_names: Optional[List[str]] = None, limit: Optional[int] = None) -> PreparedSource:
    """À appeler dans le fil principal."""
    req = QgsFeatureRequest()
    if mode == MODE_SELECTED:
        ids = layer.selectedFeatureIds()
        req.setFilterFids(ids)
        count = len(ids)
    elif mode == MODE_EXPRESSION and expression.strip():
        req.setFilterExpression(expression)
        count = -1
    else:
        count = int(layer.featureCount())
    if limit:
        req.setLimit(limit)
        count = min(count, limit) if count >= 0 else limit
    names = field_names if field_names is not None else [f.name() for f in layer.fields()]
    if names:
        req.setSubsetOfAttributes(names, layer.fields())
    tr = None
    if layer.isSpatial() and layer.crs().isValid() and layer.crs() != WGS84:
        tr = QgsCoordinateTransform(layer.crs(), WGS84, QgsProject.instance().transformContext())
    return PreparedSource(QgsVectorLayerFeatureSource(layer), req, tr, names, count, layer.name(),
                          layer.publicSource())


def geometry_info(geom: QgsGeometry, transform: Optional[QgsCoordinateTransform]) -> GeometryInfo:
    if geom is None or geom.isNull() or geom.isEmpty():
        return GeometryInfo()
    g = QgsGeometry(geom)
    if QgsWkbTypes.isCurvedType(g.wkbType()):
        g = QgsGeometry(g.constGet().segmentize())
    if transform is not None:
        g.transform(transform)
    info = GeometryInfo(empty=False)
    try:
        info.valid = g.isGeosValid()
    except Exception:
        info.valid = True
    gt = g.type()
    multi = g.isMultipart()
    if gt == Qgis.GeometryType.Point:
        pts = g.asMultiPoint() if multi else [g.asPoint()]
        info.kind, info.parts = "point", len(pts)
        if pts:
            info.point = (pts[0].x(), pts[0].y())
            info.centroid = info.point
    elif gt == Qgis.GeometryType.Line:
        lines = g.asMultiPolyline() if multi else [g.asPolyline()]
        info.kind, info.parts = "line", len(lines)
        if lines and lines[0]:
            info.line = [(p.x(), p.y()) for p in lines[0]]
    elif gt == Qgis.GeometryType.Polygon:
        polys = g.asMultiPolygon() if multi else [g.asPolygon()]
        info.kind, info.parts = "polygon", len(polys)
        if polys and polys[0]:
            info.ring = [(p.x(), p.y()) for p in polys[0][0]]
            info.holes = max(0, len(polys[0]) - 1)
    if info.kind in ("line", "polygon"):
        pos = g.pointOnSurface()
        if pos and not pos.isNull():
            p = pos.asPoint()
            info.centroid = (p.x(), p.y())
    return info


def iter_records(prep: PreparedSource, cancelled=lambda: False) -> Iterator[FeatureRecord]:
    """Parcours des entités (utilisable dans une tâche d'arrière-plan)."""
    for f in prep.source.getFeatures(prep.request):
        if cancelled():
            return
        attrs = {n: f[n] for n in prep.field_names}
        yield FeatureRecord(f.id(), attrs, geometry_info(f.geometry(), prep.transform))


def preview_rows(layer: QgsVectorLayer, mode: str, expression: str, limit: int = 50):
    """Aperçu (fil principal) : liste de (fid, {champ: valeur})."""
    prep = prepare_source(layer, mode, expression, limit=limit)
    return [(r.fid, r.attributes) for r in iter_records(prep)]


def write_back_ids(layer: QgsVectorLayer, field_name: str, ids: dict) -> int:
    """Écrit l'identifiant Kobo (instanceID) dans un champ de la couche, en mode édition
    pour que l'utilisateur garde la main (annulable avant enregistrement)."""
    idx = layer.fields().indexFromName(field_name)
    if idx < 0:
        return 0
    if not layer.isEditable():
        layer.startEditing()
    n = 0
    for fid, value in ids.items():
        if layer.changeAttributeValue(int(fid), idx, value):
            n += 1
    return n
