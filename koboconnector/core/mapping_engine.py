"""Correspondance entre les champs d'une couche QGIS et les questions d'un formulaire Kobo.

Principe : une proposition automatique n'est appliquée sans réserve que si elle est
nette (nom identique, ou similarité forte sans concurrent proche). Les propositions
moins sûres sont pré-remplies avec le statut « à confirmer ». En cas d'ambiguïté (deux
champs aussi plausibles l'un que l'autre), rien n'est rempli : l'utilisateur choisit.
"""

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from typing import Dict, List, Optional

from .asset_manager import FormSchema, Question

# Familles de champs QGIS (voir gis/layer_manager.field_family)
F_INT, F_DEC, F_TEXT, F_DATE, F_DATETIME, F_TIME, F_BOOL, F_OTHER = (
    "integer", "decimal", "text", "date", "datetime", "time", "bool", "other")

# Sources possibles d'une valeur
SRC_FIELD = "field"
SRC_GEOMETRY = "geometry"          # géométrie de l'entité, telle quelle
SRC_CENTROID = "centroid"          # point intérieur de la géométrie (pour un géopoint)
SRC_CONSTANT = "constant"
SRC_NONE = "none"

# Statuts
OK = "ok"
TO_CONFIRM = "to_confirm"
TYPE_WARNING = "type_warning"
INCOMPATIBLE = "incompatible"
AMBIGUOUS = "ambiguous"
UNMAPPED = "unmapped"
REQUIRED_MISSING = "required_missing"

AUTO_THRESHOLD = 0.92
SUGGEST_THRESHOLD = 0.72
AMBIGUITY_GAP = 0.06


@dataclass
class LayerField:
    name: str
    family: str
    alias: str = ""


@dataclass
class MappingEntry:
    xpath: str
    source: str = SRC_NONE
    value: str = ""                 # nom du champ ou valeur constante
    status: str = UNMAPPED
    score: float = 0.0
    candidates: List[str] = field(default_factory=list)
    confirmed: bool = False
    note: str = ""


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return text


def similarity(a: str, b: str) -> float:
    a, b = normalize(a), normalize(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a.replace("_", "") == b.replace("_", ""):
        return 0.97
    ratio = SequenceMatcher(None, a, b).ratio()
    # un nom contenu dans l'autre (ex. "nom" / "nom_village") est un bon indice
    if len(a) >= 3 and len(b) >= 3 and (a in b or b in a):
        ratio = max(ratio, 0.8)
    return ratio


def type_compatibility(field_family: str, q: Question) -> str:
    """OK, TYPE_WARNING ou INCOMPATIBLE pour un champ attributaire."""
    fam = q.family
    if fam in ("geopoint", "geotrace", "geoshape"):
        return TYPE_WARNING if field_family == F_TEXT else INCOMPATIBLE
    if fam == "text":
        return OK
    if fam == "integer":
        return {F_INT: OK, F_BOOL: OK, F_DEC: TYPE_WARNING, F_TEXT: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    if fam == "decimal":
        return {F_INT: OK, F_DEC: OK, F_TEXT: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    if fam == "date":
        return {F_DATE: OK, F_DATETIME: OK, F_TEXT: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    if fam == "datetime":
        return {F_DATETIME: OK, F_DATE: OK, F_TEXT: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    if fam == "time":
        return {F_TIME: OK, F_DATETIME: TYPE_WARNING, F_TEXT: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    if fam in ("select_one", "select_multiple"):
        return {F_TEXT: OK, F_INT: OK, F_BOOL: TYPE_WARNING, F_DEC: TYPE_WARNING}.get(field_family, INCOMPATIBLE)
    return INCOMPATIBLE


def geometry_compatibility(geom_kind: str, q: Question) -> Optional[str]:
    """Source géométrique adaptée à la question, ou None. ``geom_kind`` : point/line/polygon."""
    if q.type == "geopoint":
        return SRC_GEOMETRY if geom_kind == "point" else (SRC_CENTROID if geom_kind in ("line", "polygon") else None)
    if q.type == "geotrace":
        return SRC_GEOMETRY if geom_kind == "line" else None
    if q.type == "geoshape":
        return SRC_GEOMETRY if geom_kind == "polygon" else None
    return None


class Mapping:
    """Correspondance complète pour un formulaire et une couche."""

    def __init__(self, form: FormSchema, fields: List[LayerField], geom_kind: str = "none"):
        self.form = form
        self.fields = fields
        self.geom_kind = geom_kind
        self.entries: Dict[str, MappingEntry] = {q.xpath: MappingEntry(q.xpath) for q in form.exportable()}

    # -------------------------------------------------------------- proposition automatique
    def auto_map(self) -> "Mapping":
        questions = self.form.exportable()
        scores: Dict[str, List] = {}
        for q in questions:
            if q.family in ("geopoint", "geotrace", "geoshape"):
                continue
            cands = []
            for f in self.fields:
                s = max(similarity(f.name, q.name), similarity(f.alias, q.name) if f.alias else 0,
                        0.95 * similarity(f.name, q.label), 0.95 * similarity(f.alias, q.label) if f.alias else 0)
                comp = type_compatibility(f.family, q)
                if comp == INCOMPATIBLE:
                    continue
                if comp == TYPE_WARNING:
                    s -= 0.03
                if s >= SUGGEST_THRESHOLD:
                    cands.append((s, f.name))
            cands.sort(reverse=True)
            scores[q.xpath] = cands

        used = set()
        # Affectation gloutonne, meilleures correspondances d'abord
        order = sorted(scores.items(), key=lambda kv: -(kv[1][0][0] if kv[1] else 0))
        qmap = self.form.by_xpath()
        for xpath, cands in order:
            entry = self.entries[xpath]
            free = [c for c in cands if c[1] not in used]
            if not free:
                continue
            best = free[0]
            rivals = [c for c in free[1:] if best[0] - c[0] < AMBIGUITY_GAP]
            if rivals and best[0] < 1.0:
                entry.status = AMBIGUOUS
                entry.candidates = [best[1]] + [c[1] for c in rivals]
                entry.note = "several_candidates"
                continue
            self._set_field(entry, qmap[xpath], best[1], score=best[0],
                            confirmed=best[0] >= AUTO_THRESHOLD)
            used.add(best[1])

        # Géométrie : affectée seule si une unique question géographique convient
        geo_q = [q for q in self.form.geo_questions() if geometry_compatibility(self.geom_kind, q)]
        exact = [q for q in geo_q if geometry_compatibility(self.geom_kind, q) == SRC_GEOMETRY]
        pick = exact if exact else geo_q
        if len(pick) == 1:
            q = pick[0]
            self.set_geometry(q.xpath, geometry_compatibility(self.geom_kind, q), confirmed=bool(exact))
        elif len(pick) > 1:
            for q in pick:
                e = self.entries[q.xpath]
                e.status, e.note = AMBIGUOUS, "several_geo_questions"
        return self

    # -------------------------------------------------------------- édition manuelle
    def _set_field(self, entry: MappingEntry, q: Question, field_name: str, score: float = 1.0,
                   confirmed: bool = True):
        f = next((x for x in self.fields if x.name == field_name), None)
        entry.source, entry.value, entry.score = SRC_FIELD, field_name, score
        entry.candidates, entry.note = [], ""
        entry.confirmed = confirmed
        if f is None:
            entry.status, entry.note = INCOMPATIBLE, "field_missing"
            return
        comp = type_compatibility(f.family, q)
        if comp != OK:
            entry.status = comp
            entry.note = f"{f.family}->{q.family}"
        else:
            entry.status = OK if confirmed else TO_CONFIRM

    def set_field(self, xpath: str, field_name: str):
        self._set_field(self.entries[xpath], self.form.by_xpath()[xpath], field_name)

    def set_geometry(self, xpath: str, source: str = SRC_GEOMETRY, confirmed: bool = True):
        q = self.form.by_xpath()[xpath]
        e = self.entries[xpath]
        e.source, e.value, e.candidates, e.confirmed, e.score = source, "", [], confirmed, 1.0
        expected = geometry_compatibility(self.geom_kind, q)
        if expected is None or (source == SRC_GEOMETRY and expected != SRC_GEOMETRY):
            e.status, e.note = INCOMPATIBLE, f"{self.geom_kind}->{q.type}"
        else:
            e.status, e.note = (OK if confirmed else TO_CONFIRM), ""

    def set_constant(self, xpath: str, value: str):
        e = self.entries[xpath]
        e.source, e.value, e.status, e.confirmed, e.candidates, e.note = SRC_CONSTANT, value, OK, True, [], ""

    def clear(self, xpath: str):
        self.entries[xpath] = MappingEntry(xpath)

    def confirm(self, xpath: str):
        e = self.entries[xpath]
        e.confirmed = True
        if e.status == TO_CONFIRM:
            e.status = OK

    # -------------------------------------------------------------- bilan
    def refresh_required(self) -> "Mapping":
        for q in self.form.exportable():
            e = self.entries[q.xpath]
            if e.source == SRC_NONE and e.status in (UNMAPPED, REQUIRED_MISSING):
                e.status = REQUIRED_MISSING if q.required else UNMAPPED
        return self

    def active(self) -> List[MappingEntry]:
        return [e for e in self.entries.values() if e.source != SRC_NONE]

    def problems(self) -> Dict[str, List[str]]:
        self.refresh_required()
        out: Dict[str, List[str]] = {}
        for e in self.entries.values():
            if e.status not in (OK, UNMAPPED):
                out.setdefault(e.status, []).append(e.xpath)
        return out

    def blocking(self) -> List[str]:
        """Questions qui empêchent l'envoi : incompatibilités et ambiguïtés non tranchées."""
        p = self.problems()
        return p.get(INCOMPATIBLE, []) + p.get(AMBIGUOUS, [])

    # -------------------------------------------------------------- modèles
    def to_template(self, layer_name: str = "") -> dict:
        return {"format": "koboconnector-mapping/1", "form_uid": self.form.uid,
                "form_name": self.form.name, "layer": layer_name,
                "entries": [{"xpath": e.xpath, "source": e.source, "value": e.value}
                            for e in self.entries.values() if e.source != SRC_NONE]}

    def apply_template(self, data: dict) -> List[str]:
        """Applique un modèle enregistré ; renvoie les questions ignorées (absentes du
        formulaire ou dont le champ n'existe plus)."""
        skipped = []
        names = {f.name for f in self.fields}
        for item in data.get("entries", []):
            xp, src, val = item.get("xpath"), item.get("source"), item.get("value", "")
            if xp not in self.entries:
                skipped.append(xp)
                continue
            if src == SRC_FIELD:
                if val not in names:
                    skipped.append(xp)
                    continue
                self.set_field(xp, val)
            elif src in (SRC_GEOMETRY, SRC_CENTROID):
                self.set_geometry(xp, src)
            elif src == SRC_CONSTANT:
                self.set_constant(xp, val)
        return skipped


def save_template(path: str, mapping: Mapping, layer_name: str = "") -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(mapping.to_template(layer_name), fh, ensure_ascii=False, indent=2)


def load_template(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("format") != "koboconnector-mapping/1":
        raise ValueError("Ce fichier n'est pas un modèle de correspondance KoboConnector.")
    return data


def entry_dict(e: MappingEntry) -> dict:
    return asdict(e)
