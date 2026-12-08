"""Écriture des soumissions importées dans un GeoPackage, et lecture/écriture de l'état de
synchronisation stocké dans le même fichier (table ``kc_sync_meta``)."""

import datetime as dt
import json
import os
import sqlite3
from typing import Dict, List, Optional, Tuple

from qgis.core import (QgsCoordinateTransformContext, QgsFeature, QgsField, QgsFields, QgsGeometry,
                       QgsVectorFileWriter, QgsVectorLayer, QgsWkbTypes)
from qgis.PyQt.QtCore import QDate, QDateTime, Qt, QTime, QVariant

from ..core.import_engine import Column, ImportTable
from ..gis.layer_manager import WGS84

META_TABLE = "kc_sync_meta"
WKB = {"point": QgsWkbTypes.Point, "line": QgsWkbTypes.LineString, "polygon": QgsWkbTypes.Polygon,
       "none": QgsWkbTypes.NoGeometry}


def qt_value(v):
    """Python -> type Qt. Sans cette conversion, QgsFeature refuse les dates Python et
    l'écriture échoue (« Could not convert value »)."""
    if isinstance(v, dt.datetime):
        if v.tzinfo is not None:
            v = v.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return QDateTime(QDate(v.year, v.month, v.day), QTime(v.hour, v.minute, v.second), Qt.UTC)
    if isinstance(v, dt.date):
        return QDate(v.year, v.month, v.day)
    if isinstance(v, dt.time):
        return QTime(v.hour, v.minute, v.second)
    return v


def _qfield(c: Column) -> QgsField:
    t = {"integer": QVariant.LongLong, "decimal": QVariant.Double, "date": QVariant.Date,
         "datetime": QVariant.DateTime}.get(c.family, QVariant.String)
    return QgsField(c.name, t)


def make_fields(columns: List[Column]) -> QgsFields:
    fields = QgsFields()
    for c in columns:
        fields.append(_qfield(c))
    return fields


def write_table(table: ImportTable, path: str, layer_name: str, overwrite_layer: bool = True) -> Tuple[str, int]:
    """Crée (ou remplace) la couche ``layer_name`` dans le GeoPackage ``path``.
    Renvoie (URI de la couche, nombre d'entités écrites)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    fields = make_fields(table.columns)
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = layer_name
    opts.fileEncoding = "UTF-8"
    if os.path.exists(path):
        opts.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if overwrite_layer
                                     else QgsVectorFileWriter.AppendToLayerNoNewFields)
    else:
        opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteFile
    writer = QgsVectorFileWriter.create(path, fields, WKB[table.geom_kind], WGS84,
                                        QgsCoordinateTransformContext(), opts)
    if writer.hasError() != QgsVectorFileWriter.NoError:
        msg = writer.errorMessage()
        del writer
        raise IOError(msg)
    n = 0
    for row, wkt in zip(table.rows, table.wkts):
        f = QgsFeature(fields)
        f.setAttributes([qt_value(row.get(c.name)) for c in table.columns])
        if wkt:
            f.setGeometry(QgsGeometry.fromWkt(wkt))
        if not writer.addFeature(f):
            msg = writer.errorMessage()
            del writer
            raise IOError(msg)
        n += 1
    del writer  # ferme le fichier
    return f"{path}|layername={layer_name}", n


def save_meta(path: str, layer_name: str, meta: dict) -> None:
    con = sqlite3.connect(path, timeout=30)
    try:
        con.execute(f"CREATE TABLE IF NOT EXISTS {META_TABLE} (layer TEXT PRIMARY KEY, meta TEXT, updated TEXT)")
        con.execute(f"INSERT OR REPLACE INTO {META_TABLE} (layer, meta, updated) VALUES (?, ?, ?)",
                    (layer_name, json.dumps(meta, ensure_ascii=False, default=str),
                     dt.datetime.now().isoformat(timespec="seconds")))
        con.commit()
    finally:
        con.close()


def load_meta(path: str, layer_name: str) -> Optional[dict]:
    if not os.path.exists(path):
        return None
    con = sqlite3.connect(path, timeout=30)
    try:
        row = con.execute(f"SELECT meta FROM {META_TABLE} WHERE layer = ?", (layer_name,)).fetchone()
    except sqlite3.OperationalError:
        return None
    finally:
        con.close()
    return json.loads(row[0]) if row else None


def synced_layers(path: str) -> List[str]:
    if not os.path.exists(path):
        return []
    con = sqlite3.connect(path, timeout=30)
    try:
        return [r[0] for r in con.execute(f"SELECT layer FROM {META_TABLE} ORDER BY layer")]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def split_uri(uri: str) -> Tuple[str, str]:
    """« chemin.gpkg|layername=x » -> (chemin, x)."""
    path, _, rest = uri.partition("|")
    name = ""
    for part in rest.split("|"):
        if part.startswith("layername="):
            name = part.split("=", 1)[1]
    return path, name


def columns_to_meta(columns: List[Column]) -> List[dict]:
    return [{"name": c.name, "family": c.family, "key": c.key, "media": c.media, "repeat": c.repeat,
             "qtype": c.question.type if c.question is not None else ""} for c in columns]


def open_layer(path: str, layer_name: str) -> QgsVectorLayer:
    lyr = QgsVectorLayer(f"{path}|layername={layer_name}", layer_name, "ogr")
    if not lyr.isValid():
        raise IOError(f"Couche introuvable : {layer_name} dans {path}")
    return lyr


def add_missing_fields(layer: QgsVectorLayer, columns: List[Column]) -> List[str]:
    """Ajoute les colonnes apparues dans le formulaire (nouvelle version) sans toucher aux
    colonnes existantes. Renvoie les noms ajoutés."""
    existing = {f.name().lower() for f in layer.fields()}
    new = [c for c in columns if c.name.lower() not in existing]
    if new:
        layer.dataProvider().addAttributes([_qfield(c) for c in new])
        layer.updateFields()
    return [c.name for c in new]


def feature_index(layer: QgsVectorLayer) -> Dict[int, int]:
    """kobo_id -> fid."""
    idx = layer.fields().indexFromName("kobo_id")
    out = {}
    if idx < 0:
        return out
    from qgis.core import QgsFeatureRequest
    req = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry).setSubsetOfAttributes([idx])
    for f in layer.getFeatures(req):
        v = f[idx]
        if v is not None and not (hasattr(v, "isNull") and v.isNull()):
            out[int(v)] = f.id()
    return out
