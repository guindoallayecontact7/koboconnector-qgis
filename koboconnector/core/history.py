"""Historique des opérations et export des rapports (CSV, Excel).

L'historique est un fichier JSON Lines dans le dossier de données du plugin. Il ne
contient ni jeton ni donnée de soumission : seulement des compteurs, des noms de
formulaires et de couches, des durées et des messages d'erreur nettoyés.
"""

import csv
import datetime as dt
import json
import os
from typing import Dict, List, Optional

from .security import redact

EXPORT, IMPORT, SYNC, CONNECT, VALIDATE = "export", "import", "sync", "connect", "validate"


class History:
    def __init__(self, folder: str):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "history.jsonl")

    def add(self, kind: str, *, account: str = "", form: str = "", layer: str = "", ok: bool = True,
            counts: Optional[Dict[str, int]] = None, duration_s: float = 0.0, message: str = "",
            dry_run: bool = False) -> dict:
        entry = {"time": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "kind": kind,
                 "account": account, "form": form, "layer": layer, "ok": bool(ok),
                 "dry_run": bool(dry_run), "counts": counts or {},
                 "duration_s": round(float(duration_s or 0), 2), "message": redact(message or "")}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def entries(self, limit: Optional[int] = None) -> List[dict]:
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        out.reverse()  # plus récent d'abord
        return out[:limit] if limit else out

    def clear(self):
        if os.path.exists(self.path):
            os.replace(self.path, self.path + ".old")

    def totals(self) -> Dict[str, object]:
        t = {"sent": 0, "imported": 0, "errors": 0, "operations": 0, "last_sync": "", "last_export": "",
             "last_import": ""}
        for e in self.entries():
            if e.get("dry_run"):
                continue
            c = e.get("counts") or {}
            t["operations"] += 1
            t["sent"] += int(c.get("sent", 0) or 0)
            t["imported"] += int(c.get("imported", 0) or 0) + int(c.get("inserted", 0) or 0)
            t["errors"] += int(c.get("failed", 0) or 0) + (0 if e.get("ok") else 1)
            key = {"sync": "last_sync", "export": "last_export", "import": "last_import"}.get(e.get("kind"))
            if key and not t[key]:
                t[key] = e.get("time", "")
        return t


COLUMNS = ["time", "kind", "account", "form", "layer", "ok", "dry_run", "selected", "valid", "invalid",
           "sent", "duplicates", "imported", "inserted", "updated", "failed", "conflicts", "duration_s", "message"]


def _flat(e: dict) -> dict:
    row = {k: e.get(k, "") for k in COLUMNS}
    for k, v in (e.get("counts") or {}).items():
        if k in row:
            row[k] = v
    return row


def export_csv(entries: List[dict], path: str) -> str:
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter=";")
        w.writeheader()
        for e in entries:
            w.writerow(_flat(e))
    return path


def export_xlsx(entries: List[dict], path: str, headers: Optional[Dict[str, str]] = None) -> str:
    """Excel via openpyxl (livré avec QGIS). Lève ImportError s'il manque."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Historique"
    ws.append([(headers or {}).get(c, c) for c in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F6FB2")
    for e in entries:
        r = _flat(e)
        ws.append([r[c] if not isinstance(r[c], bool) else ("oui" if r[c] else "non") for c in COLUMNS])
    for col in ws.columns:
        width = max(len(str(c.value or "")) for c in col[:200])
        ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    ws.freeze_panes = "A2"
    wb.save(path)
    return path


def export_issues_csv(rows: List[dict], path: str) -> str:
    """Détail d'un rapport de validation (une ligne par problème)."""
    fields = ["fid", "level", "question", "code", "value", "hint"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=";")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    return path
