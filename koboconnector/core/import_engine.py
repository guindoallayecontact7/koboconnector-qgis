"""Transformation des soumissions Kobo en lignes de table attributaire + géométrie WKT.

La partie écriture (GeoPackage) est dans ``gis/gpkg_writer.py`` ; ce module ne dépend pas
de QGIS et se teste avec des soumissions simulées.

Colonnes système ajoutées à chaque couche importée :
``kobo_id`` (_id, identifiant unique Kobo), ``kobo_uuid``, ``instance_id``,
``submitted_at``, ``submitted_by``, ``validation``, ``form_version`` et, pour la
synchronisation, ``kc_hash`` (empreinte du contenu distant), ``kc_local_hash``
(empreinte des valeurs locales au moment de l'écriture), ``kc_sync_status``,
``kc_synced_at``.
"""

import datetime as dt
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .asset_manager import FormSchema, Question
from ..utils.converters import ConversionError, parse_geo

SYSTEM_FIELDS = [
    ("kobo_id", "integer"), ("kobo_uuid", "text"), ("instance_id", "text"),
    ("submitted_at", "datetime"), ("submitted_by", "text"), ("validation", "text"),
    ("form_version", "text"),
]
SYNC_FIELDS = [("kc_hash", "text"), ("kc_local_hash", "text"), ("kc_sync_status", "text"),
               ("kc_synced_at", "datetime"), ("kc_media", "text")]
SKIP_TYPES = {"note", "begin_group", "end_group", "end_repeat"}
GEOLOCATION = "_geolocation"


@dataclass
class Column:
    name: str            # nom du champ dans la couche
    family: str          # integer / decimal / text / date / datetime
    key: str             # clé dans la soumission (xpath complet)
    question: Optional[Question] = None
    media: bool = False
    repeat: bool = False


@dataclass
class ImportOptions:
    geometry: str = "auto"        # xpath d'une question géo, "_geolocation", "none" ou "auto"
    include_unknown: bool = True  # clés présentes dans les données mais absentes du formulaire
    label_values: bool = False    # remplacer les codes de choix par leurs libellés
    keep_repeats_json: bool = True


@dataclass
class ImportTable:
    columns: List[Column]
    geom_kind: str                       # point / line / polygon / none
    geom_key: str
    rows: List[dict] = field(default_factory=list)
    wkts: List[Optional[str]] = field(default_factory=list)
    attachments: List[List[dict]] = field(default_factory=list)
    warnings: Dict[str, int] = field(default_factory=dict)

    def warn(self, code: str, n: int = 1):
        self.warnings[code] = self.warnings.get(code, 0) + n


def _field_name(q: Question, used: set) -> str:
    base = re.sub(r"[^A-Za-z0-9_]", "_", q.name)[:60] or "q"
    name = base
    if name.lower() in used:
        name = re.sub(r"[^A-Za-z0-9_]", "_", q.xpath.replace("/", "__"))[:60]
    i = 2
    while name.lower() in used:
        name = f"{base}_{i}"
        i += 1
    used.add(name.lower())
    return name


def choose_geometry(form: FormSchema, preferred: str = "auto") -> Tuple[str, str]:
    """(clé, type) de la géométrie à utiliser. Type : point / line / polygon / none."""
    geo = form.geo_questions()
    kinds = {"geopoint": "point", "geotrace": "line", "geoshape": "polygon"}
    if preferred == "none":
        return "", "none"
    if preferred == GEOLOCATION:
        return GEOLOCATION, "point"
    if preferred not in ("", "auto"):
        q = form.by_xpath().get(preferred)
        if q is not None and q.type in kinds:
            return q.xpath, kinds[q.type]
    for t in ("geopoint", "geoshape", "geotrace"):
        for q in geo:
            if q.type == t:
                return q.xpath, kinds[t]
    return "", "none"


def build_columns(form: FormSchema, sample_keys: Iterable[str] = (), options: ImportOptions = ImportOptions()) -> List[Column]:
    used = {n for n, _ in SYSTEM_FIELDS + SYNC_FIELDS}
    cols = [Column(n, f, n) for n, f in SYSTEM_FIELDS]
    repeats = set()
    for q in form.questions:
        if q.type in SKIP_TYPES:
            continue
        if q.in_repeat:
            top = q.xpath.split("/")
            # la clé de la répétition est le chemin du groupe répété le plus haut
            for i in range(1, len(top)):
                key = "/".join(top[:i])
                if not any(x.xpath.startswith(key + "/") and not x.in_repeat for x in form.questions):
                    repeats.add(key)
                    break
            continue
        fam = q.family
        family = {"integer": "integer", "decimal": "decimal", "date": "date",
                  "datetime": "datetime"}.get(fam, "text")
        if options.label_values and fam in ("select_one", "select_multiple"):
            family = "text"
        cols.append(Column(_field_name(q, used), family, q.xpath, q, media=(fam == "media")))
    for key in sorted(repeats):
        name = re.sub(r"[^A-Za-z0-9_]", "_", key.split("/")[-1])[:55]
        while name.lower() in used:
            name += "_r"
        used.add(name.lower())
        cols.append(Column(name, "text", key, None, repeat=True))
    if options.include_unknown:
        known = {c.key for c in cols} | set(repeats)
        for k in sample_keys:
            if k in known or k.startswith("_") or k in ("__version__", "meta/instanceID", "formhub/uuid",
                                                        "meta/rootUuid", "meta/deprecatedID"):
                continue
            if any(k.startswith(r + "/") for r in repeats):
                continue
            name = re.sub(r"[^A-Za-z0-9_]", "_", k.replace("/", "__"))[:60]
            while name.lower() in used:
                name += "_x"
            used.add(name.lower())
            cols.append(Column(name, "text", k, None))
            known.add(k)
    for n, f in SYNC_FIELDS:
        cols.append(Column(n, f, n))
    return cols


def submission_hash(sub: dict) -> str:
    """Empreinte du contenu d'une soumission (toutes clés, ordre indifférent)."""
    raw = json.dumps(sub, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()


def norm_value(v) -> str:
    """Représentation stable d'une valeur, identique qu'elle vienne de Python ou de Qt."""
    if v is None:
        return ""
    is_null = getattr(v, "isNull", None)
    if callable(is_null):
        try:
            if is_null():
                return ""
        except TypeError:
            pass
    for attr in ("toPyDateTime", "toPyDate", "toPyTime"):
        fn = getattr(v, attr, None)
        if callable(fn):
            v = fn()
            break
    if isinstance(v, dt.datetime):
        if v.tzinfo is not None:
            v = v.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return v.isoformat(timespec="seconds")
    if isinstance(v, (dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        if math.isnan(v):
            return ""
        return repr(round(v, 9)).rstrip("0").rstrip(".") if not v.is_integer() else str(int(v))
    return str(v)


def local_hash(values: Dict[str, object], columns: List[str], wkt: Optional[str] = "") -> str:
    # Les valeurs vides sont ignorées : une colonne ajoutée plus tard (nouvelle version du
    # formulaire) ne change pas l'empreinte des entités où elle reste vide.
    parts = []
    for c in sorted(columns):
        v = norm_value(values.get(c))
        if v != "":
            parts.append(f"{c}={v}")
    if wkt:
        parts.append("geom=" + _round_wkt(wkt))
    return hashlib.sha1("\x1f".join(parts).encode("utf-8"), usedforsecurity=False).hexdigest()


def _round_wkt(wkt: str) -> str:
    text = re.sub(r"\s*\(\s*", "(", wkt.upper().strip())
    text = re.sub(r"\s*\)\s*", ")", text)
    text = re.sub(r"\s*,\s*", ",", text)
    return re.sub(r"-?\d+(?:\.\d+)?(?:E-?\d+)?", lambda m: f"{float(m.group(0)):.7f}", text)


def parse_datetime(text) -> Optional[dt.datetime]:
    if not text:
        return None
    s = str(text).strip().replace("Z", "+00:00")
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is not None:
        d = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return d


def convert_for_column(col: Column, raw):
    if raw is None or raw == "":
        return None
    f = col.family
    try:
        if f == "integer":
            return int(float(raw))
        if f == "decimal":
            return float(raw)
        if f == "date":
            return dt.date.fromisoformat(str(raw)[:10])
        if f == "datetime":
            d = parse_datetime(raw)
            if d is None:
                raise ValueError
            return d
    except (ValueError, TypeError):
        raise ConversionError("import_type", raw)
    if isinstance(raw, (list, dict)):
        return json.dumps(raw, ensure_ascii=False)
    return str(raw)


def geometry_wkt(kind: str, text) -> Optional[str]:
    if not text:
        return None
    if isinstance(text, (list, tuple)):  # _geolocation = [lat, lon]
        if len(text) < 2 or text[0] is None or text[1] is None:
            return None
        return f"POINT ({float(text[1]):.8f} {float(text[0]):.8f})"
    pts = parse_geo(text)
    xy = ", ".join(f"{lon:.8f} {lat:.8f}" for lat, lon, _, _ in pts)
    if kind == "point":
        lat, lon = pts[0][0], pts[0][1]
        return f"POINT ({lon:.8f} {lat:.8f})"
    if kind == "line":
        if len(pts) < 2:
            raise ConversionError("too_few_vertices", len(pts))
        return f"LINESTRING ({xy})"
    if kind == "polygon":
        if pts[0][:2] != pts[-1][:2]:
            xy += f", {pts[0][1]:.8f} {pts[0][0]:.8f}"
            n = len(pts) + 1
        else:
            n = len(pts)
        if n < 4:
            raise ConversionError("too_few_vertices", n)
        return f"POLYGON (({xy}))"
    return None


def _label_of(q: Question, value: str) -> str:
    labels = {c.name: c.label for c in q.choices}
    if q.family == "select_multiple":
        return "; ".join(labels.get(v, v) for v in str(value).split())
    return labels.get(str(value), str(value))


def flatten(form: FormSchema, submissions: List[dict], options: ImportOptions = ImportOptions()) -> ImportTable:
    keys = []
    seen = set()
    for s in submissions:
        for k in s:
            if k not in seen:
                seen.add(k)
                keys.append(k)
    cols = build_columns(form, keys, options)
    geom_key, kind = choose_geometry(form, options.geometry)
    table = ImportTable(cols, kind, geom_key)
    question_cols = question_columns(cols)
    for s in submissions:
        row = {}
        for c in cols:
            if c.key == "kobo_id":
                row[c.name] = s.get("_id")
            elif c.key == "kobo_uuid":
                row[c.name] = s.get("_uuid")
            elif c.key == "instance_id":
                row[c.name] = s.get("meta/instanceID") or (f"uuid:{s.get('_uuid')}" if s.get("_uuid") else None)
            elif c.key == "submitted_at":
                row[c.name] = parse_datetime(s.get("_submission_time"))
            elif c.key == "submitted_by":
                row[c.name] = s.get("_submitted_by")
            elif c.key == "validation":
                row[c.name] = (s.get("_validation_status") or {}).get("label") or None
            elif c.key == "form_version":
                row[c.name] = s.get("__version__")
            elif c.key in dict(SYNC_FIELDS):
                row[c.name] = None
            else:
                raw = s.get(c.key)
                if c.repeat:
                    row[c.name] = json.dumps(raw, ensure_ascii=False) if raw and options.keep_repeats_json else None
                    continue
                if raw is not None and options.label_values and c.question is not None and \
                        c.question.family in ("select_one", "select_multiple"):
                    raw = _label_of(c.question, raw)
                try:
                    row[c.name] = convert_for_column(c, raw)
                except ConversionError:
                    row[c.name] = None
                    table.warn("value_not_converted")
        try:
            wkt = geometry_wkt(kind, s.get(geom_key)) if geom_key else None
        except ConversionError:
            wkt = None
            table.warn("geometry_unreadable")
        if geom_key and wkt is None:
            table.warn("geometry_missing")
        row["kc_hash"] = submission_hash(s)
        row["kc_local_hash"] = local_hash(row, question_cols, wkt)
        row["kc_sync_status"] = "synced"
        row["kc_synced_at"] = dt.datetime.now().replace(microsecond=0)
        table.rows.append(row)
        table.wkts.append(wkt)
        table.attachments.append(list(s.get("_attachments") or []))
    return table


def question_columns(columns: List[Column]) -> List[str]:
    """Colonnes prises en compte dans l'empreinte locale (hors colonnes système)."""
    system = dict(SYSTEM_FIELDS)
    system.update(dict(SYNC_FIELDS))
    return [c.name for c in columns if c.key not in system]


def build_query(date_from: Optional[str] = None, date_to: Optional[str] = None,
                ids: Optional[List[int]] = None, min_id: Optional[int] = None,
                validation: Optional[str] = None) -> Optional[dict]:
    """Filtre Mongo pour ``/data/`` (``query``). Dates au format AAAA-MM-JJ."""
    q: dict = {}
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = f"{date_from}T00:00:00"
        if date_to:
            rng["$lte"] = f"{date_to}T23:59:59"
        q["_submission_time"] = rng
    if ids:
        q["_id"] = {"$in": [int(i) for i in ids]}
    elif min_id is not None:
        q["_id"] = {"$gt": int(min_id)}
    if validation:
        q["_validation_status.uid"] = validation
    return q or None


def parse_id_list(text: str) -> List[int]:
    """« 12, 15-18 30 » -> [12, 15, 16, 17, 18, 30]."""
    out: List[int] = []
    for part in re.split(r"[\s,;]+", text or ""):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a), int(b)
            if b < a or b - a > 100000:
                raise ValueError(part)
            out.extend(range(a, b + 1))
        else:
            out.append(int(part))
    return sorted(set(out))
