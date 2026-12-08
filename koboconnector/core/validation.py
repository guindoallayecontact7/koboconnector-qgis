"""Contrôle qualité avant envoi et construction des soumissions.

Entrée : des ``FeatureRecord`` (attributs + géométrie déjà en WGS 84) préparés côté QGIS,
une ``Mapping`` et la structure du formulaire. Sortie : un ``ValidationReport`` avec, pour
chaque entité, les erreurs (bloquantes), les avertissements et la soumission prête à
l'envoi.
"""

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import constraints
from .asset_manager import FormSchema
from .mapping_engine import (AMBIGUOUS, INCOMPATIBLE, SRC_CENTROID, SRC_CONSTANT, SRC_FIELD,
                             SRC_GEOMETRY, Mapping)
from ..utils.converters import (ConversionError, convert_value, line_to_geotrace,
                                point_to_geopoint, ring_to_geoshape)

ERROR, WARNING = "error", "warning"


@dataclass
class GeometryInfo:
    """Géométrie d'une entité, transformée en WGS 84 par la couche QGIS."""
    kind: str = "none"                       # point / line / polygon / none
    point: Optional[Tuple[float, float]] = None
    line: Optional[List[Tuple[float, float]]] = None
    ring: Optional[List[Tuple[float, float]]] = None
    centroid: Optional[Tuple[float, float]] = None
    parts: int = 0                           # nombre de parties (multi-géométries)
    holes: int = 0
    empty: bool = True
    valid: bool = True


@dataclass
class FeatureRecord:
    fid: Any
    attributes: Dict[str, Any]
    geometry: GeometryInfo = field(default_factory=GeometryInfo)


@dataclass
class Issue:
    level: str
    xpath: str
    code: str
    value: Any = None
    hint: str = ""


@dataclass
class FeatureResult:
    fid: Any
    values: Dict[str, str] = field(default_factory=dict)  # xpath -> texte XForm
    issues: List[Issue] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not any(i.level == ERROR for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.level == WARNING for i in self.issues)


@dataclass
class ValidationReport:
    results: List[FeatureResult]
    mapping_errors: List[Issue] = field(default_factory=list)
    started: str = ""
    duration_s: float = 0.0

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def valid_count(self) -> int:
        return sum(1 for r in self.results if r.valid)

    @property
    def invalid_count(self) -> int:
        return self.total - self.valid_count

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.results if r.valid and r.has_warnings)

    def can_send(self) -> bool:
        return not self.mapping_errors and self.valid_count > 0

    def issue_summary(self) -> Dict[Tuple[str, str, str], int]:
        out: Dict[Tuple[str, str, str], int] = {}
        for r in self.results:
            for i in r.issues:
                key = (i.level, i.xpath, i.code)
                out[key] = out.get(key, 0) + 1
        return out


def _geo_value(source: str, qtype: str, g: GeometryInfo, issues: List[Issue], xpath: str) -> Optional[str]:
    if g.empty:
        return None
    if not g.valid:
        issues.append(Issue(WARNING, xpath, "invalid_geometry"))
    try:
        if source == SRC_CENTROID:
            if not g.centroid:
                return None
            return point_to_geopoint(*g.centroid)
        if qtype == "geopoint" and g.point:
            if g.parts > 1:
                issues.append(Issue(WARNING, xpath, "multipart_first_only", g.parts))
            return point_to_geopoint(*g.point)
        if qtype == "geotrace" and g.line:
            if g.parts > 1:
                issues.append(Issue(WARNING, xpath, "multipart_first_only", g.parts))
            return line_to_geotrace(g.line)
        if qtype == "geoshape" and g.ring:
            if g.parts > 1:
                issues.append(Issue(WARNING, xpath, "multipart_first_only", g.parts))
            if g.holes:
                issues.append(Issue(WARNING, xpath, "holes_dropped", g.holes))
            return ring_to_geoshape(g.ring)
    except ConversionError as exc:
        issues.append(Issue(ERROR, xpath, exc.code, exc.value, exc.hint))
        return None
    issues.append(Issue(ERROR, xpath, "geometry_type_mismatch", g.kind))
    return None


def validate(records: List[FeatureRecord], mapping: Mapping, check_constraints: bool = True) -> ValidationReport:
    t0 = dt.datetime.now()
    form: FormSchema = mapping.form
    qmap = form.by_xpath()
    mapping.refresh_required()
    mapping_errors = []
    for e in mapping.entries.values():
        if e.status in (INCOMPATIBLE, AMBIGUOUS):
            mapping_errors.append(Issue(ERROR, e.xpath, f"mapping_{e.status}", e.value))
    active = mapping.active()
    unsupported_constraints = set()
    results = []
    for rec in records:
        res = FeatureResult(rec.fid)
        failed = set()   # questions dont la valeur n'a pas pu être convertie (erreur déjà signalée)
        for e in active:
            q = qmap[e.xpath]
            raw = None
            try:
                if e.source == SRC_FIELD:
                    raw = rec.attributes.get(e.value)
                    val = convert_value(q, raw)
                elif e.source == SRC_CONSTANT:
                    raw = e.value
                    val = convert_value(q, raw)
                elif e.source in (SRC_GEOMETRY, SRC_CENTROID):
                    val = _geo_value(e.source, q.type, rec.geometry, res.issues, e.xpath)
                else:
                    val = None
            except ConversionError as exc:
                res.issues.append(Issue(ERROR, e.xpath, exc.code, raw, exc.hint))
                failed.add(e.xpath)
                continue
            if val is not None:
                res.values[e.xpath] = val

        by_name = {qmap[x].name: v for x, v in res.values.items()}
        for q in form.exportable():
            val = res.values.get(q.xpath)
            if val is None:
                if q.required and q.xpath not in failed:
                    level = WARNING if q.relevant else ERROR
                    res.issues.append(Issue(level, q.xpath, "required_conditional" if q.relevant else "required"))
                continue
            if check_constraints and q.constraint:
                try:
                    if not constraints.evaluate(q.constraint, val, by_name):
                        res.issues.append(Issue(ERROR, q.xpath, "constraint", val, q.constraint_message or q.constraint))
                except constraints.Unsupported:
                    unsupported_constraints.add(q.xpath)
                except Exception:
                    unsupported_constraints.add(q.xpath)
        results.append(res)

    for xp in sorted(unsupported_constraints):
        for r in results:
            if xp in r.values:
                r.issues.append(Issue(WARNING, xp, "constraint_not_checked", None, qmap[xp].constraint))
    return ValidationReport(results, mapping_errors, t0.isoformat(timespec="seconds"),
                            (dt.datetime.now() - t0).total_seconds())


def build_submission(values: Dict[str, str], instance_id: str, version: str = "",
                     extra_meta: Optional[Dict[str, str]] = None, formhub_uuid: str = "") -> dict:
    """Assemble le JSON d'une soumission : les chemins ``groupe/question`` deviennent des
    objets imbriqués, ``meta/instanceID`` porte l'identifiant unique."""
    sub: Dict[str, Any] = {}
    for xpath, value in values.items():
        node = sub
        parts = [p for p in xpath.split("/") if p]
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = value
    if version:
        sub["__version__"] = version
    if formhub_uuid:
        sub["formhub"] = {"uuid": formhub_uuid}
    meta = sub.setdefault("meta", {})
    meta["instanceID"] = instance_id
    if extra_meta:
        meta.update(extra_meta)
    return sub
