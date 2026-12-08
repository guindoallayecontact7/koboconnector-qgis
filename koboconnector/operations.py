"""Opérations complètes (import, synchronisation) qui combinent le client Kobo, le cœur
métier et l'écriture GeoPackage. Ces fonctions s'exécutent dans une tâche
d'arrière-plan : elles ne touchent ni à l'interface ni au projet QGIS.
"""

import datetime as dt
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from qgis.core import QgsFeature, QgsFeatureRequest, QgsGeometry

from .core import import_engine as ie
from .core import synchronization as S
from .core.asset_manager import FormSchema, parse_form
from .core.import_engine import ImportOptions
from .gis import gpkg_writer as G
from .utils.converters import ConversionError, line_to_geotrace, point_to_geopoint, ring_to_geoshape

Progress = Callable[[float], None]


def _noop(*_a, **_k):
    return None


def safe_name(text: str, default: str = "kobo") -> str:
    name = re.sub(r"[^A-Za-z0-9_]+", "_", text or "").strip("_").lower()
    return (name or default)[:50]


# ============================================================== import
@dataclass
class ImportResult:
    uri: str = ""
    path: str = ""
    layer_name: str = ""
    count: int = 0
    total_remote: int = 0
    geom_kind: str = "none"
    warnings: Dict[str, int] = field(default_factory=dict)
    media_downloaded: int = 0
    media_failed: int = 0
    duration_s: float = 0.0
    form_name: str = ""


def fetch_all(client, uid: str, query: Optional[dict], progress: Progress, cancelled, max_items=None,
              page_size: int = 300) -> List[dict]:
    total = client.count_submissions(uid, query)
    if max_items:
        total = min(total, max_items)
    out = []
    for sub in client.iter_submissions(uid, query=query, page_size=page_size, max_items=max_items):
        if cancelled():
            from .core.errors import CANCELLED, KoboError
            raise KoboError(CANCELLED)
        out.append(sub)
        if total:
            progress(min(99.0, 100.0 * len(out) / total))
    return out


def download_media(client, table, path: str, layer_name: str, cancelled, progress: Progress) -> (int, int):
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), f"{layer_name}_media")
    ok = failed = 0
    n_total = sum(len(a) for a in table.attachments) or 1
    done = 0
    for row, atts in zip(table.rows, table.attachments):
        local = []
        for att in atts:
            if cancelled():
                return ok, failed
            url = att.get("download_url") or att.get("download_large_url") or ""
            fname = os.path.basename((att.get("filename") or att.get("media_file_basename") or "fichier").replace("\\", "/"))
            if not url:
                failed += 1
                continue
            sub_dir = os.path.join(folder, str(row.get("kobo_id")))
            os.makedirs(sub_dir, exist_ok=True)
            dest = os.path.join(sub_dir, fname)
            try:
                if not os.path.exists(dest):
                    client.download(url, dest)
                local.append(os.path.relpath(dest, os.path.dirname(os.path.abspath(path))))
                ok += 1
            except Exception:
                failed += 1
            done += 1
            progress(100.0 * done / n_total)
        row["kc_media"] = json.dumps(local, ensure_ascii=False) if local else None
    return ok, failed


def do_import(client, uid: str, path: str, layer_name: str, *, options: ImportOptions = ImportOptions(),
              query: Optional[dict] = None, max_items: Optional[int] = None, with_media: bool = False,
              language: Optional[str] = None, account_id: str = "", progress: Progress = _noop,
              cancelled=lambda: False, page_size: int = 300) -> ImportResult:
    t0 = time.monotonic()
    asset = client.get_asset(uid)
    form = parse_form(asset, language)
    progress(2)
    subs = fetch_all(client, uid, query, lambda p: progress(2 + p * 0.7), cancelled, max_items, page_size)
    table = ie.flatten(form, subs, options)
    progress(75)
    res = ImportResult(path=path, layer_name=layer_name, total_remote=len(subs), geom_kind=table.geom_kind,
                       form_name=form.name)
    if with_media:
        res.media_downloaded, res.media_failed = download_media(
            client, table, path, layer_name, cancelled, lambda p: progress(75 + p * 0.15))
    res.uri, res.count = G.write_table(table, path, layer_name, overwrite_layer=True)
    G.save_meta(path, layer_name, {
        "format": "koboconnector-sync/1", "form_uid": uid, "form_name": form.name,
        "server": client.base, "account_id": account_id, "geom_key": table.geom_key,
        "geom_kind": table.geom_kind, "query": query, "options": options.__dict__,
        "language": language, "hash_columns": ie.question_columns(table.columns),
        "columns": G.columns_to_meta(table.columns),
        "last_sync": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "with_media": with_media, "page_size": page_size})
    res.warnings = dict(table.warnings)
    res.duration_s = time.monotonic() - t0
    progress(100)
    return res


# ============================================================== synchronisation
@dataclass
class SyncAnalysis:
    path: str
    layer_name: str
    meta: dict
    form: FormSchema
    table: ie.ImportTable
    plan: S.SyncPlan
    remote_by_id: Dict[int, int] = field(default_factory=dict)  # kobo_id -> index dans table.rows
    local_status: Dict[int, S.LocalState] = field(default_factory=dict)
    new_columns: List[str] = field(default_factory=list)  # questions ajoutées au formulaire depuis l'import

    @property
    def has_work(self) -> bool:
        return self.plan.has_changes or bool(self.new_columns)


def _geom_wkt(g: QgsGeometry) -> str:
    if g is None or g.isNull() or g.isEmpty():
        return ""
    return g.asWkt(8)


def read_local_states(layer, hash_columns: List[str]) -> List[S.LocalState]:
    names = [f.name() for f in layer.fields()]
    present = [c for c in hash_columns if c in names]
    out = []
    for f in layer.getFeatures(QgsFeatureRequest()):
        kid = f["kobo_id"]
        if kid is None or (hasattr(kid, "isNull") and kid.isNull()):
            continue
        vals = {c: f[c] for c in present}
        cur = ie.local_hash(vals, present, _geom_wkt(f.geometry()))
        out.append(S.LocalState(f.id(), int(kid), ie.norm_value(f["kc_hash"]), ie.norm_value(f["kc_local_hash"]),
                                cur, ie.norm_value(f["kc_sync_status"])))
    return out


def sync_analyze(client, path: str, layer_name: str, progress: Progress = _noop,
                 cancelled=lambda: False) -> SyncAnalysis:
    meta = G.load_meta(path, layer_name)
    if not meta:
        raise ValueError("no_sync_meta")
    uid = meta["form_uid"]
    asset = client.get_asset(uid)
    form = parse_form(asset, meta.get("language"))
    progress(3)
    subs = fetch_all(client, uid, meta.get("query"), lambda p: progress(3 + p * 0.8), cancelled,
                     page_size=int(meta.get("page_size") or 300))
    opts = ImportOptions(**{k: v for k, v in (meta.get("options") or {}).items()
                            if k in ImportOptions.__dataclass_fields__})
    opts.geometry = meta.get("geom_key") or opts.geometry
    table = ie.flatten(form, subs, opts)
    layer = G.open_layer(path, layer_name)
    states = read_local_states(layer, meta.get("hash_columns") or ie.question_columns(table.columns))
    remote = {int(r["kobo_id"]): r["kc_hash"] for r in table.rows if r.get("kobo_id") is not None}
    plan = S.make_plan(remote, states)
    progress(100)
    return SyncAnalysis(path, layer_name, meta, form, table, plan,
                        {int(r["kobo_id"]): i for i, r in enumerate(table.rows) if r.get("kobo_id") is not None},
                        {s.kobo_id: s for s in states},
                        [c.name for c in G.missing_columns(layer, table.columns)])


def _local_geo_value(geom: QgsGeometry, qtype: str) -> Optional[str]:
    if geom is None or geom.isNull() or geom.isEmpty():
        return None
    try:
        if qtype == "geopoint":
            p = geom.asMultiPoint()[0] if geom.isMultipart() else geom.asPoint()
            return point_to_geopoint(p.x(), p.y())
        if qtype == "geotrace":
            line = geom.asMultiPolyline()[0] if geom.isMultipart() else geom.asPolyline()
            return line_to_geotrace([(p.x(), p.y()) for p in line])
        if qtype == "geoshape":
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            return ring_to_geoshape([(p.x(), p.y()) for p in poly[0]])
    except (ConversionError, IndexError):
        return None
    return None


@dataclass
class SyncResult:
    inserted: int = 0
    updated: int = 0
    pushed: int = 0
    push_failed: int = 0
    flagged_deleted: int = 0
    kept: int = 0
    added_fields: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    duration_s: float = 0.0


def sync_apply(client, an: SyncAnalysis, actions: Dict[str, List[int]], progress: Progress = _noop,
               cancelled=lambda: False) -> SyncResult:
    t0 = time.monotonic()
    res = SyncResult()
    layer = G.open_layer(an.path, an.layer_name)
    res.added_fields = G.add_missing_fields(layer, an.table.columns)
    prov = layer.dataProvider()
    fields = layer.fields()
    fidx = G.feature_index(layer)
    uid = an.meta["form_uid"]
    qmap = an.form.by_xpath()
    rows = an.table.rows
    now = dt.datetime.now().replace(microsecond=0)

    # 1. Envoi des modifications locales choisies (valeurs simples uniquement)
    pushed_ids = []
    editable_cols = {c.name: c.key for c in an.table.columns
                     if c.question is not None and not c.repeat and not c.media
                     and c.question.family not in ("geopoint", "geotrace", "geoshape")}
    geo_q = qmap.get(an.meta.get("geom_key") or "")
    for n, kid in enumerate(actions.get("push", [])):
        if cancelled():
            break
        fid = fidx.get(kid)
        ridx = an.remote_by_id.get(kid)
        if fid is None or ridx is None:
            continue
        feat = layer.getFeature(fid)
        local_vals = {c: feat[c] for c in editable_cols if fields.indexFromName(c) >= 0}
        data = S.changed_values(local_vals, rows[ridx], {c: editable_cols[c] for c in local_vals}, ie.norm_value)
        if geo_q is not None:
            local_geo = _local_geo_value(feat.geometry(), geo_q.type)
            remote_wkt = an.table.wkts[ridx] or ""
            if local_geo and ie._round_wkt(_geom_wkt(feat.geometry())) != ie._round_wkt(remote_wkt):
                data[geo_q.xpath] = local_geo
        if not data:
            continue
        try:
            client.bulk_update(uid, [kid], data)
            pushed_ids.append(kid)
            res.pushed += 1
        except Exception as exc:
            res.push_failed += 1
            res.errors.append(f"{kid}: {exc}")
        progress(10 * (n + 1) / max(1, len(actions.get("push", []))))

    # Les soumissions envoyées sont relues pour stocker leur nouvelle empreinte
    refreshed = {}
    if pushed_ids:
        subs = list(client.iter_submissions(uid, query={"_id": {"$in": pushed_ids}}))
        t2 = ie.flatten(an.form, subs, ImportOptions(**{k: v for k, v in (an.meta.get("options") or {}).items()
                                                        if k in ImportOptions.__dataclass_fields__}))
        for r, w in zip(t2.rows, t2.wkts):
            refreshed[int(r["kobo_id"])] = (r, w)

    def row_attrs(row) -> Dict[int, object]:
        out = {}
        for c in an.table.columns:
            i = fields.indexFromName(c.name)
            if i >= 0 and c.name != "kc_media":
                out[i] = G.qt_value(row.get(c.name))
        return out

    st_idx = fields.indexFromName("kc_sync_status")
    at_idx = fields.indexFromName("kc_synced_at")

    # 2. Mises à jour locales depuis Kobo
    changes, geoms = {}, {}
    for kid in actions.get("update_local", []):
        fid, ridx = fidx.get(kid), an.remote_by_id.get(kid)
        if fid is None or ridx is None:
            continue
        changes[fid] = row_attrs(rows[ridx])
        w = an.table.wkts[ridx]
        geoms[fid] = QgsGeometry.fromWkt(w) if w else QgsGeometry()
    # colonnes texte des questions GPS (ex. « position » = "lat lon alt préc") : après l'envoi
    # d'une géométrie, elles doivent suivre la valeur relue, sinon l'empreinte locale ne
    # correspond plus et l'entité reste « modifiée dans QGIS » (constaté en test réel le 08/12/2026).
    geo_cols = [c.name for c in an.table.columns
                if c.question is not None and c.question.family in ("geopoint", "geotrace", "geoshape")
                and fields.indexFromName(c.name) >= 0]
    for kid, (row, w) in refreshed.items():
        fid = fidx.get(kid)
        if fid is None:
            continue
        # après envoi : on garde les valeurs locales, seules les empreintes et le texte GPS changent
        changes[fid] = {fields.indexFromName("kc_hash"): row["kc_hash"],
                        fields.indexFromName("kc_local_hash"): row["kc_local_hash"],
                        st_idx: "synced", at_idx: G.qt_value(now)}
        for name in geo_cols:
            changes[fid][fields.indexFromName(name)] = G.qt_value(row.get(name))
    if changes:
        if not prov.changeAttributeValues(changes):
            res.errors.append("changeAttributeValues")
        res.updated = len(changes) - len(refreshed)
    if geoms and not prov.changeGeometryValues(geoms):
        res.errors.append("changeGeometryValues")
    progress(50)

    # 3. Ajouts
    new_feats = []
    for kid in actions.get("insert", []):
        ridx = an.remote_by_id.get(kid)
        if ridx is None or kid in fidx:
            continue
        f = QgsFeature(fields)
        for i, v in row_attrs(rows[ridx]).items():
            f.setAttribute(i, v)
        w = an.table.wkts[ridx]
        if w:
            f.setGeometry(QgsGeometry.fromWkt(w))
        new_feats.append(f)
    if new_feats:
        ok, _ = prov.addFeatures(new_feats)
        if not ok:
            res.errors.append("addFeatures")
        else:
            res.inserted = len(new_feats)
    progress(80)

    # 4. Statuts : supprimés côté Kobo, modifications locales conservées, conflits
    status_changes = {}
    for kid in actions.get("flag_deleted", []):
        if kid in fidx:
            status_changes[fidx[kid]] = {st_idx: "deleted_remote", at_idx: G.qt_value(now)}
    res.flagged_deleted = len(status_changes)
    conflicts = set(an.plan.conflicts)
    for kid in actions.get("keep", []):
        if kid in fidx:
            status_changes[fidx[kid]] = {st_idx: "conflict" if kid in conflicts else "local_modified"}
            res.kept += 1
    if status_changes:
        prov.changeAttributeValues(status_changes)

    meta = dict(an.meta)
    meta["hash_columns"] = sorted(set(meta.get("hash_columns") or []) | set(ie.question_columns(an.table.columns)))
    meta["columns"] = G.columns_to_meta(an.table.columns)
    meta["last_sync"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    G.save_meta(an.path, an.layer_name, meta)
    res.duration_s = time.monotonic() - t0
    progress(100)
    return res
