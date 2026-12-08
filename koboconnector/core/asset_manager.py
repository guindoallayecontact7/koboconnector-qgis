"""Formulaires Kobo : résumé des projets et lecture de la structure XLSForm.

La structure vient de ``content`` dans le détail d'un asset (``GET /api/v2/assets/{uid}/``).
Clés observées sur le serveur : ``survey`` (lignes avec ``type``, ``name``/``$autoname``,
``$xpath``, ``label`` (liste par traduction), ``required``, ``constraint``,
``relevant``, ``select_from_list_name``...), ``choices`` (``list_name``, ``name``,
``label``), ``settings`` (``id_string``, ``version``) et ``translations``.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Types XLSForm regroupés par famille de valeur
TEXT_TYPES = {"text", "barcode", "hidden", "acknowledge"}
INT_TYPES = {"integer"}
DEC_TYPES = {"decimal", "range"}
DATE_TYPES = {"date"}
TIME_TYPES = {"time"}
DATETIME_TYPES = {"datetime", "start", "end"}
SELECT_ONE = {"select_one", "select_one_from_file", "rank"}
SELECT_MULTIPLE = {"select_multiple", "select_multiple_from_file"}
GEO_TYPES = {"geopoint", "geotrace", "geoshape"}
MEDIA_TYPES = {"image", "audio", "video", "file", "background-audio", "background-video"}
META_TYPES = {"start", "end", "today", "deviceid", "username", "phonenumber", "subscriberid",
              "simserial", "audit", "email", "start-geopoint", "calculate", "note",
              "xml-external", "csv-external", "begin_group", "end_group", "begin_repeat",
              "end_repeat", "begin_score", "end_score", "begin_rank", "end_rank", "score__row",
              "rank__level", "begin_kobomatrix", "end_kobomatrix"}

EXPORTABLE = TEXT_TYPES | INT_TYPES | DEC_TYPES | DATE_TYPES | TIME_TYPES | {"datetime"} | \
    SELECT_ONE | SELECT_MULTIPLE | GEO_TYPES


@dataclass
class Choice:
    name: str
    label: str


@dataclass
class Question:
    name: str
    xpath: str
    type: str
    label: str = ""
    required: bool = False
    constraint: str = ""
    constraint_message: str = ""
    relevant: str = ""
    hint: str = ""
    default: str = ""
    list_name: str = ""
    choices: List[Choice] = field(default_factory=list)
    in_repeat: bool = False
    parameters: str = ""

    @property
    def family(self) -> str:
        t = self.type
        if t in INT_TYPES:
            return "integer"
        if t in DEC_TYPES:
            return "decimal"
        if t in DATE_TYPES:
            return "date"
        if t in TIME_TYPES:
            return "time"
        if t in DATETIME_TYPES:
            return "datetime"
        if t in SELECT_ONE:
            return "select_one"
        if t in SELECT_MULTIPLE:
            return "select_multiple"
        if t in GEO_TYPES:
            return t
        if t in MEDIA_TYPES:
            return "media"
        return "text"

    @property
    def exportable(self) -> bool:
        """Peut recevoir une valeur depuis une couche QGIS."""
        return self.type in EXPORTABLE and not self.in_repeat

    def choice_names(self) -> List[str]:
        return [c.name for c in self.choices]


@dataclass
class FormSchema:
    uid: str
    name: str
    id_string: str
    version: str
    questions: List[Question]
    deployed: bool = True
    languages: List[str] = field(default_factory=list)
    formhub_uuid: str = ""          # ``deployment__uuid`` : identifiant du formulaire côté KoboCAT

    def by_name(self) -> Dict[str, Question]:
        return {q.name: q for q in self.questions}

    def by_xpath(self) -> Dict[str, Question]:
        return {q.xpath: q for q in self.questions}

    def exportable(self) -> List[Question]:
        return [q for q in self.questions if q.exportable]

    def geo_questions(self) -> List[Question]:
        return [q for q in self.questions if q.type in GEO_TYPES and not q.in_repeat]

    def repeat_questions(self) -> List[Question]:
        return [q for q in self.questions if q.in_repeat]


@dataclass
class AssetSummary:
    uid: str
    name: str
    description: str
    owner: str
    date_created: str
    date_modified: str
    date_deployed: str
    deployed: bool
    active: bool
    submission_count: int
    last_submission: str
    status: str

    @classmethod
    def from_api(cls, a: dict) -> "AssetSummary":
        settings = a.get("settings") or {}
        desc = settings.get("description") if isinstance(settings, dict) else ""
        status = a.get("deployment_status") or ("deployed" if a.get("has_deployment") else "draft")
        return cls(uid=a.get("uid", ""), name=a.get("name") or a.get("uid", ""),
                   description=desc or "", owner=a.get("owner__username") or "",
                   date_created=a.get("date_created") or "", date_modified=a.get("date_modified") or "",
                   date_deployed=a.get("date_deployed") or "",
                   deployed=bool(a.get("has_deployment")),
                   active=bool(a.get("deployment__active")),
                   submission_count=int(a.get("deployment__submission_count") or 0),
                   last_submission=a.get("deployment__last_submission_time") or "",
                   status=status)

    def matches(self, text: str) -> bool:
        text = (text or "").strip().lower()
        if not text:
            return True
        return any(text in (v or "").lower() for v in (self.name, self.uid, self.description, self.owner))


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("true", "yes", "1", "true()")


def _label(value, idx: int) -> str:
    if isinstance(value, list):
        if 0 <= idx < len(value) and value[idx]:
            return str(value[idx])
        return next((str(v) for v in value if v), "")
    return str(value or "")


def language_index(content: dict, preferred: Optional[str] = None) -> Tuple[int, List[str]]:
    langs = [t or "" for t in (content.get("translations") or [None])]
    wanted = preferred or (content.get("settings") or {}).get("default_language") or ""
    for i, lang in enumerate(langs):
        if wanted and lang and (lang == wanted or lang.lower().startswith(wanted.lower()[:2])):
            return i, langs
    return 0, langs


def parse_form(asset: dict, preferred_language: Optional[str] = None) -> FormSchema:
    """Construit la structure d'un formulaire à partir du détail de l'asset."""
    content = asset.get("content") or {}
    idx, langs = language_index(content, preferred_language)
    choices: Dict[str, List[Choice]] = {}
    for c in content.get("choices") or []:
        name = c.get("name") or c.get("$autovalue")
        if name is None:
            continue
        choices.setdefault(c.get("list_name", ""), []).append(Choice(str(name), _label(c.get("label"), idx)))

    questions: List[Question] = []
    stack: List[Tuple[str, str]] = []  # (type, name) des groupes ouverts
    for row in content.get("survey") or []:
        t = (row.get("type") or "").strip()
        name = row.get("name") or row.get("$autoname") or ""
        if t in ("begin_group", "begin_repeat", "begin_kobomatrix", "begin_score", "begin_rank"):
            stack.append((t, name))
            continue
        if t in ("end_group", "end_repeat", "end_kobomatrix", "end_score", "end_rank"):
            if stack:
                stack.pop()
            continue
        if not name:
            continue
        list_name = row.get("select_from_list_name") or ""
        if not list_name and t.split(" ")[0] in SELECT_ONE | SELECT_MULTIPLE and " " in t:
            t, list_name = t.split(" ", 1)  # forme "select_one liste" de certains imports
        xpath = row.get("$xpath") or "/".join([n for _, n in stack if n] + [name])
        questions.append(Question(
            name=name, xpath=xpath, type=t, label=_label(row.get("label"), idx) or name,
            required=_truthy(row.get("required")), constraint=row.get("constraint") or "",
            constraint_message=_label(row.get("constraint_message"), idx),
            relevant=row.get("relevant") or "", hint=_label(row.get("hint"), idx),
            default=str(row.get("default") or ""), list_name=list_name,
            choices=list(choices.get(list_name, [])),
            in_repeat=any(kind == "begin_repeat" for kind, _ in stack),
            parameters=str(row.get("parameters") or "")))

    return FormSchema(uid=asset.get("uid", ""), name=asset.get("name") or "",
                      id_string=deployed_xform_id(asset),
                      version=asset.get("deployed_version_id") or asset.get("version_id") or "",
                      questions=questions, deployed=bool(asset.get("has_deployment")),
                      languages=[lg for lg in langs if lg],
                      formhub_uuid=str(asset.get("deployment__uuid") or ""))


_EXPORT_ID = re.compile(r"/exports/([^/?#]+)/")


def deployed_xform_id(asset: dict) -> str:
    """Identifiant du XForm déployé, attendu par l'envoi OpenRosa (champ ``id``).

    KoboToolbox déploie le formulaire sous l'uid de l'asset, pas sous le ``form_id`` de
    l'XLSForm (vérifié le 08/12/2026 : ``formList`` et racine ``<aXXX id="aXXX">``). Les
    liens d'export KoboCAT (``…/exports/<id>/xls/``) donnent l'identifiant réel ; à défaut,
    on prend l'uid.
    """
    for url in (asset.get("deployment__data_download_links") or {}).values():
        m = _EXPORT_ID.search(str(url))
        if m:
            return m.group(1)
    return asset.get("uid", "")
