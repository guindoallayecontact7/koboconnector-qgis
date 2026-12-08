"""Envoi d'entités QGIS vers un formulaire Kobo existant (création de soumissions).

On ne crée jamais de formulaire ici : chaque entité valide devient une soumission du
formulaire choisi, envoyée par l'API OpenRosa JSON.

Reprise après interruption : chaque envoi a un journal (JSON) qui fixe, entité par entité,
l'identifiant ``meta/instanceID``. Cet identifiant est déterministe (uuid5 du travail et de
l'entité). Si l'envoi est relancé, le serveur répond 202 « doublon exact » pour ce qui était
déjà arrivé : rien n'est créé deux fois.
"""

import datetime as dt
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from . import errors as E
from .errors import KoboError
from .validation import ValidationReport, build_submission

NAMESPACE = uuid.UUID("6f7c2a0e-6b0b-4b7e-9d0e-6b6f626f636f")
PENDING, SENT, DUPLICATE, FAILED, SKIPPED = "pending", "sent", "duplicate", "failed", "skipped"
FATAL = (E.AUTH, E.FORBIDDEN, E.NOT_FOUND, E.NETWORK, E.TIMEOUT, E.SERVER, E.INSECURE)


def instance_id_for(job_id: str, fid) -> str:
    return "uuid:" + str(uuid.uuid5(NAMESPACE, f"{job_id}:{fid}"))


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


class ExportJournal:
    """Journal d'un envoi, enregistré sur disque après chaque soumission."""

    def __init__(self, path: str, data: dict):
        self.path = path
        self.data = data

    @classmethod
    def create(cls, folder: str, form_uid: str, id_string: str, version: str, owner: str,
               layer_name: str, layer_source: str, fids: List, persist: bool = True,
               formhub_uuid: str = "") -> "ExportJournal":
        """``persist=False`` : journal en mémoire seulement (mode essai à blanc)."""
        job_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
        data = {"format": "koboconnector-export/1", "job_id": job_id, "created": now_iso(),
                "form_uid": form_uid, "id_string": id_string, "version": version, "owner": owner,
                "formhub_uuid": formhub_uuid,
                "layer_name": layer_name, "layer_source": layer_source, "finished": None,
                "items": {str(f): {"instance_id": instance_id_for(job_id, f), "status": PENDING,
                                   "error": "", "time": ""} for f in fids}}
        j = cls(os.path.join(folder, f"export_{job_id}.json") if persist else "", data)
        if persist:
            os.makedirs(folder, exist_ok=True)
            j.save()
        return j

    @classmethod
    def load(cls, path: str) -> "ExportJournal":
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("format") != "koboconnector-export/1":
            raise ValueError("Journal d'envoi non reconnu.")
        return cls(path, data)

    @staticmethod
    def unfinished(folder: str) -> List["ExportJournal"]:
        out = []
        if not os.path.isdir(folder):
            return out
        for name in sorted(os.listdir(folder), reverse=True):
            if name.startswith("export_") and name.endswith(".json"):
                try:
                    j = ExportJournal.load(os.path.join(folder, name))
                except Exception as exc:  # journal illisible : ignoré
                    logging.getLogger("KoboConnector").warning("journal d'envoi illisible %s : %s", name, exc)
                    continue
                if j.pending_fids():
                    out.append(j)
        return out

    @property
    def job_id(self) -> str:
        return self.data["job_id"]

    def item(self, fid) -> dict:
        return self.data["items"][str(fid)]

    def pending_fids(self) -> List[str]:
        return [k for k, v in self.data["items"].items() if v["status"] in (PENDING, FAILED)]

    def counts(self) -> Dict[str, int]:
        out = {PENDING: 0, SENT: 0, DUPLICATE: 0, FAILED: 0, SKIPPED: 0}
        for v in self.data["items"].values():
            out[v["status"]] = out.get(v["status"], 0) + 1
        return out

    def mark(self, fid, status: str, error: str = "", instance_id: Optional[str] = None):
        it = self.item(fid)
        it["status"], it["error"], it["time"] = status, error, now_iso()
        if instance_id:
            it["instance_id"] = instance_id

    def save(self):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)


@dataclass
class ExportResult:
    job_id: str = ""
    dry_run: bool = False
    selected: int = 0
    valid: int = 0
    invalid: int = 0
    sent: int = 0
    duplicates: int = 0
    failed: int = 0
    skipped: int = 0
    stopped: str = ""                       # code d'erreur qui a interrompu l'envoi
    stopped_detail: str = ""
    duration_s: float = 0.0
    errors: List[dict] = field(default_factory=list)
    sent_ids: Dict[str, str] = field(default_factory=dict)  # fid -> instanceID
    payload_preview: List[dict] = field(default_factory=list)


def run_export(client, report: ValidationReport, journal: ExportJournal, *, dry_run: bool = False,
               delay_s: float = 0.0, progress: Callable[[int, int], None] = lambda a, b: None,
               cancelled: Callable[[], bool] = lambda: False,
               log: Callable[[str], None] = lambda m: None) -> ExportResult:
    """Envoie les entités valides du rapport. Les invalides sont marquées « skipped »."""
    t0 = time.monotonic()
    d = journal.data
    res = ExportResult(job_id=journal.job_id, dry_run=dry_run, selected=report.total,
                       valid=report.valid_count, invalid=report.invalid_count)
    todo = [r for r in report.results if journal.item(r.fid)["status"] in (PENDING, FAILED)]
    for r in report.results:
        if not r.valid and journal.item(r.fid)["status"] in (PENDING, FAILED):
            journal.mark(r.fid, SKIPPED, "invalid")
    todo = [r for r in todo if r.valid]
    total = len(todo)
    for n, r in enumerate(todo, 1):
        if cancelled():
            res.stopped = E.CANCELLED
            break
        inst = journal.item(r.fid)["instance_id"]
        sub = build_submission(r.values, inst, d.get("version", ""), formhub_uuid=d.get("formhub_uuid", ""))
        if dry_run:
            if len(res.payload_preview) < 20:
                res.payload_preview.append({"fid": r.fid, "submission": sub})
            res.sent += 1
            progress(n, total)
            continue
        try:
            out = client.submit(d["id_string"], sub, owner=d.get("owner") or None)
        except KoboError as exc:
            if exc.code == E.CONFLICT:
                journal.mark(r.fid, FAILED, "conflict")
                res.failed += 1
                res.errors.append({"fid": r.fid, "code": exc.code, "detail": exc.detail})
            elif exc.code in FATAL or exc.code == E.CANCELLED:
                res.stopped, res.stopped_detail = exc.code, exc.detail
                journal.save()
                break
            else:
                journal.mark(r.fid, FAILED, exc.code)
                res.failed += 1
                res.errors.append({"fid": r.fid, "code": exc.code, "detail": exc.detail})
        else:
            if out["status"] == "duplicate":
                journal.mark(r.fid, DUPLICATE, instance_id=out.get("instanceID"))
                res.duplicates += 1
            else:
                journal.mark(r.fid, SENT, instance_id=out.get("instanceID"))
                res.sent += 1
            res.sent_ids[str(r.fid)] = journal.item(r.fid)["instance_id"]
        journal.save()
        progress(n, total)
        if delay_s:
            time.sleep(delay_s)
    if not dry_run:
        c = journal.counts()
        res.skipped = c.get(SKIPPED, 0)
        if not journal.pending_fids():
            d["finished"] = now_iso()
        journal.save()
    else:
        res.skipped = report.invalid_count
    res.duration_s = time.monotonic() - t0
    log(f"export {journal.job_id}: {res.sent} envoyées, {res.duplicates} déjà présentes, "
        f"{res.failed} en échec, arrêt={res.stopped or 'non'}")
    return res
