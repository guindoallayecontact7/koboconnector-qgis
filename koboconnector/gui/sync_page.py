"""Page Synchronisation et synchronisation planifiée."""

import os

from qgis.core import QgsProject
from qgis.PyQt.QtCore import QObject, QTimer
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QMessageBox, QSpinBox,
                                 QSplitter, QVBoxLayout, QWidget)
from qgis.PyQt.QtCore import Qt

from .. import operations as ops
from ..core import import_engine as ie
from ..core import synchronization as S
from ..gis import gpkg_writer as G
from ..utils.i18n import error_text, tr
from ..utils.logger import log
from ..workers.tasks import run_task
from .widgets import Banner, ProgressPanel, button, hint, item, label, make_table, section, short_date

CATS = [S.NEW, S.REMOTE_CHANGED, S.LOCAL_CHANGED, S.CONFLICT, S.DELETED_REMOTE, S.UNCHANGED, "duplicates_local"]


def synced_project_layers():
    """Couches du projet issues d'un import KoboConnector : [(layer, path, name, meta)]."""
    out = []
    seen = set()
    for lyr in QgsProject.instance().mapLayers().values():
        if lyr.providerType() != "ogr":
            continue
        path, name = G.split_uri(lyr.source())
        if not path.lower().endswith(".gpkg") or not name:
            continue
        key = (os.path.normcase(os.path.abspath(path)), name)
        if key in seen:
            continue
        meta = G.load_meta(path, name)
        if meta:
            seen.add(key)
            out.append((lyr, path, name, meta))
    return out


def conflict_details(an: ops.SyncAnalysis):
    """kobo_id -> colonnes qui diffèrent entre QGIS et Kobo (conflits seulement)."""
    out = {}
    if not an.plan.conflicts:
        return out
    layer = G.open_layer(an.path, an.layer_name)
    idx = G.feature_index(layer)
    cols = [c for c in ie.question_columns(an.table.columns) if layer.fields().indexFromName(c) >= 0]
    for kid in an.plan.conflicts:
        fid, ridx = idx.get(kid), an.remote_by_id.get(kid)
        if fid is None or ridx is None:
            continue
        f = layer.getFeature(fid)
        row = an.table.rows[ridx]
        out[kid] = [c for c in cols if ie.norm_value(f[c]) != ie.norm_value(row.get(c))]
    return out


class SyncPage(QWidget):
    def __init__(self, ctx, scheduler=None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.scheduler = scheduler
        self.analysis = None
        self.details = {}
        self._task = None
        root = QVBoxLayout(self)
        root.addWidget(hint(tr("sync.intro")))
        row = QHBoxLayout()
        row.addWidget(label(tr("sync.layer")))
        self.layer_combo = QComboBox()
        self.layer_combo.currentIndexChanged.connect(self._on_layer)
        row.addWidget(self.layer_combo, 1)
        row.addWidget(button(tr("btn.refresh"), "", self.reload_layers, "refresh"))
        self.analyze_btn = button(tr("sync.analyze"), "secondary", self.analyze)
        row.addWidget(self.analyze_btn)
        root.addLayout(row)
        self.info = label("", "Hint", wrap=True)
        root.addWidget(self.info)
        self.banner = Banner()
        root.addWidget(self.banner)
        self.progress = ProgressPanel()
        self.progress.cancel_requested.connect(lambda: self._task and self._task.cancel())
        root.addWidget(self.progress)

        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.cats = make_table([tr("rep.col.kind"), "#"])
        self.cats.setColumnWidth(0, 300)
        ll.addWidget(self.cats, 1)
        self.opt_remote = QCheckBox(tr("sync.opt_remote"))
        self.opt_remote.setChecked(True)
        self.opt_push = QCheckBox(tr("sync.opt_push"))
        ll.addWidget(self.opt_remote)
        ll.addWidget(self.opt_push)
        ll.addWidget(hint(tr("sync.opt_push_note")))
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(section(tr("sync.conflicts")))
        self.conflicts = make_table(["kobo_id", tr("rep.col.details"), tr("rep.col.result")])
        self.conflicts.setColumnWidth(1, 260)
        rl.addWidget(self.conflicts, 1)
        split.addWidget(right)
        split.setSizes([380, 520])
        root.addWidget(split, 1)
        arow = QHBoxLayout()
        arow.addStretch(1)
        self.apply_btn = button(tr("sync.apply"), "primary", self.apply)
        self.apply_btn.setEnabled(False)
        arow.addWidget(self.apply_btn)
        root.addLayout(arow)

        # planification
        box = QGroupBox(tr("sync.schedule"))
        bl = QHBoxLayout(box)
        self.auto = QCheckBox(tr("sync.schedule"))
        self.auto.setChecked(ctx.setting("sync_auto"))
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 1440)
        self.minutes.setValue(ctx.setting("sync_minutes"))
        bl.addWidget(self.auto)
        bl.addWidget(label(tr("sync.every")))
        bl.addWidget(self.minutes)
        bl.addWidget(label(tr("sync.minutes")))
        bl.addWidget(hint(tr("sync.schedule_note")), 1)
        self.auto.toggled.connect(self._save_schedule)
        self.minutes.valueChanged.connect(self._save_schedule)
        root.addWidget(box)
        self.reload_layers()
        QgsProject.instance().layersAdded.connect(lambda *_: self.reload_layers())
        QgsProject.instance().layersRemoved.connect(lambda *_: self.reload_layers())

    # ------------------------------------------------------------------
    def _save_schedule(self, *_):
        self.ctx.set_setting("sync_auto", self.auto.isChecked())
        self.ctx.set_setting("sync_minutes", self.minutes.value())
        if self.scheduler:
            self.scheduler.configure()

    def reload_layers(self):
        self.layer_combo.blockSignals(True)
        self.layer_combo.clear()
        self._layers = synced_project_layers()
        for i, (lyr, path, name, meta) in enumerate(self._layers):
            self.layer_combo.addItem(f"{lyr.name()} ({meta.get('form_name', '')})", i)
        self.layer_combo.blockSignals(False)
        if not self._layers:
            self.info.setText(tr("sync.no_layer"))
        self._on_layer()

    def _current(self):
        i = self.layer_combo.currentData()
        return self._layers[i] if i is not None and i < len(self._layers) else None

    def _on_layer(self, *_):
        cur = self._current()
        self.analysis = None
        self.cats.setRowCount(0)
        self.conflicts.setRowCount(0)
        self.apply_btn.setEnabled(False)
        self.analyze_btn.setEnabled(cur is not None)
        if cur:
            lyr, path, name, meta = cur
            self.info.setText(f"{meta.get('form_name', '')} · {meta.get('server', '')} · "
                              + tr("sync.last", when=short_date(meta.get("last_sync", "")) or tr("common.never"))
                              + f"\n{path}")

    def analyze(self):
        cur = self._current()
        if not cur:
            return
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "warning")
            return
        lyr, path, name, meta = cur
        if lyr.isEditable():
            self.banner.show_message(tr("imp.layer_open_edit", layer=lyr.name()), "error")
            return
        client = self.ctx.new_client()
        self.banner.clear_message()
        self.progress.start(tr("sync.analyzing"))

        def work(task):
            client.cancelled = task.isCanceled
            an = ops.sync_analyze(client, path, name, task.setProgress, task.isCanceled)
            return an, conflict_details(an)

        def done(res):
            self.progress.finish()
            self.analysis, self.details = res
            self._show_plan()

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")

        self._task = run_task(tr("sync.analyzing"), work, done, fail, on_progress=self.progress.set_progress)

    def _show_plan(self):
        counts = self.analysis.plan.counts()
        self.cats.setRowCount(0)
        for c in CATS:
            r = self.cats.rowCount()
            self.cats.insertRow(r)
            self.cats.setItem(r, 0, item(tr(f"sync.cat.{c}")))
            self.cats.setItem(r, 1, item(counts.get(c, 0), align_right=True))
        self.conflicts.setRowCount(0)
        for kid in self.analysis.plan.conflicts:
            r = self.conflicts.rowCount()
            self.conflicts.insertRow(r)
            self.conflicts.setItem(r, 0, item(kid, kid))
            self.conflicts.setItem(r, 1, item(", ".join(self.details.get(kid, []))))
            cb = QComboBox()
            cb.addItem(tr("sync.c.keep"), S.KEEP_LOCAL)
            cb.addItem(tr("sync.c.remote"), S.TAKE_REMOTE)
            cb.addItem(tr("sync.c.push"), S.PUSH_LOCAL)
            self.conflicts.setCellWidget(r, 2, cb)
        if self.analysis.new_columns:
            cols = self.analysis.new_columns
            self.banner.show_message(tr("sync.new_columns", n=len(cols), names=names_text(cols)), "info")
            self.apply_btn.setEnabled(True)
        elif self.analysis.plan.has_changes:
            self.banner.show_message(tr("sync.intro"), "info")
            self.apply_btn.setEnabled(True)
        else:
            self.banner.show_message(tr("sync.nothing"), "success")
            self.apply_btn.setEnabled(False)

    def _choices(self):
        out = {}
        for r in range(self.conflicts.rowCount()):
            kid = self.conflicts.item(r, 0).data(0x0100)
            cb = self.conflicts.cellWidget(r, 2)
            out[int(kid)] = cb.currentData()
        return out

    def apply(self):
        an = self.analysis
        if not an:
            return
        cur = self._current()
        lyr = cur[0] if cur else None
        if lyr is not None and lyr.isEditable():
            self.banner.show_message(tr("imp.layer_open_edit", layer=lyr.name()), "error")
            return
        actions = S.resolve(an.plan, self._choices(), push_local_changes=self.opt_push.isChecked(),
                            apply_remote_changes=self.opt_remote.isChecked())
        lines = []
        if an.new_columns:
            lines.append(tr("sync.line.columns", n=len(an.new_columns), names=names_text(an.new_columns)))
        for key, k in (("insert", "sync.line.insert"), ("update_local", "sync.line.update"),
                       ("push", "sync.line.push"), ("flag_deleted", "sync.line.flag")):
            if actions[key]:
                lines.append(tr(k, n=len(actions[key])))
        if not lines:
            self.banner.show_message(tr("sync.nothing"), "info")
            return
        if QMessageBox.question(self, "KoboConnector", tr("sync.confirm", lines="\n".join(lines))) != QMessageBox.StandardButton.Yes:
            return
        client = self.ctx.new_client()
        self.progress.start(tr("common.working"))
        self.apply_btn.setEnabled(False)

        def work(task):
            client.cancelled = task.isCanceled
            return ops.sync_apply(client, an, actions, task.setProgress, task.isCanceled)

        def done(res):
            self.progress.finish()
            reload_project_layers(an.path, an.layer_name)
            text = tr("sync.done", ins=res.inserted, upd=res.updated, push=res.pushed, flag=res.flagged_deleted,
                      kept=res.kept)
            if res.added_fields:
                text += " " + tr("sync.done_columns", n=len(res.added_fields), names=names_text(res.added_fields))
            if res.errors:
                text += "\n" + "; ".join(res.errors[:5])
            self.banner.show_message(text, "warning" if res.errors else "success")
            self.ctx.add_history("sync", form=an.meta.get("form_name", ""), layer=an.layer_name,
                                 ok=not res.errors,
                                 counts={"inserted": res.inserted, "updated": res.updated, "sent": 0,
                                         "pushed": res.pushed, "failed": res.push_failed,
                                         "conflicts": len(an.plan.conflicts), "columns": len(res.added_fields)},
                                 duration_s=res.duration_s, message="; ".join(res.errors[:3]))
            self.analysis = None
            self.cats.setRowCount(0)
            self.conflicts.setRowCount(0)
            self.reload_layers()

        def fail(exc):
            self.progress.finish()
            self.apply_btn.setEnabled(True)
            self.banner.show_message(error_text(exc), "error")

        self._task = run_task(tr("sync.apply"), work, done, fail, on_progress=self.progress.set_progress)


def names_text(names, limit=5):
    """« a, b, c » ou « a, b, c, d, e… (+3) » pour les longues listes."""
    names = list(names)
    text = ", ".join(names[:limit])
    return text + (f"… (+{len(names) - limit})" if len(names) > limit else "")


def reload_project_layers(path, layer_name):
    target = os.path.normcase(os.path.abspath(path))
    for lyr in QgsProject.instance().mapLayers().values():
        p, n = G.split_uri(lyr.source())
        if p and os.path.normcase(os.path.abspath(p)) == target and n == layer_name:
            lyr.dataProvider().reloadData()
            lyr.updateFields()
            lyr.triggerRepaint()


class SyncScheduler(QObject):
    """Synchronisation automatique pendant la session : ajoute seulement les nouvelles
    soumissions, signale le reste dans la barre de messages."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.run_once)
        self._running = False
        self.configure()

    def configure(self):
        self.timer.stop()
        if self.ctx.setting("sync_auto"):
            self.timer.start(max(1, self.ctx.setting("sync_minutes")) * 60 * 1000)

    def stop(self):
        self.timer.stop()

    def run_once(self):
        if self._running or not self.ctx.connected:
            return
        for lyr, path, name, meta in synced_project_layers():
            if lyr.isEditable():
                continue
            if meta.get("account_id") and self.ctx.account and meta["account_id"] != self.ctx.account.id:
                continue
            self._sync_one(lyr, path, name)

    def _sync_one(self, lyr, path, name):
        client = self.ctx.new_client()
        self._running = True

        def work(task):
            client.cancelled = task.isCanceled
            an = ops.sync_analyze(client, path, name, cancelled=task.isCanceled)
            acts = S.scheduled_actions(an.plan)
            res = None
            # ajouter des colonnes ne modifie aucune valeur existante : fait aussi en automatique
            if acts["insert"] or an.new_columns:
                res = ops.sync_apply(client, an, {"insert": acts["insert"]}, cancelled=task.isCanceled)
            return an, acts, res

        def done(out):
            self._running = False
            an, acts, res = out
            if res is not None:
                reload_project_layers(path, name)
                if res.added_fields:
                    self.ctx.message(tr("sync.auto_columns", n=len(res.added_fields), layer=lyr.name(),
                                        names=names_text(res.added_fields)), "info", 10)
                if res.inserted:
                    self.ctx.message(tr("sync.auto_done", n=res.inserted, layer=lyr.name()), "success")
                self.ctx.add_history("sync", form=an.meta.get("form_name", ""), layer=name,
                                     counts={"inserted": res.inserted, "columns": len(res.added_fields)},
                                     duration_s=res.duration_s, message="auto")
            if acts["pending"]:
                self.ctx.message(tr("sync.auto_pending", n=len(acts["pending"]), layer=lyr.name()), "info", 10)

        def fail(exc):
            self._running = False
            log("warning", f"synchronisation planifiée {name}: {exc}")

        run_task(f"KoboConnector sync {name}", work, done, fail)
