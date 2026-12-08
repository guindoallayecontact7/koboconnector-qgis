"""Assistant d'envoi QGIS -> Kobo en 7 étapes.

1 couche · 2 formulaire · 3 correspondance · 4 validation · 5 aperçu · 6 confirmation · 7 rapport.
"""

import json
import os
import webbrowser

from qgis.core import QgsMapLayerProxyModel, QgsProject
from qgis.gui import QgsExpressionLineEdit, QgsMapLayerComboBox
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QFont
from qgis.PyQt.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout,
                                 QHBoxLayout, QInputDialog, QMessageBox, QPlainTextEdit, QRadioButton,
                                 QStackedWidget, QVBoxLayout, QWidget)

from ..core import errors as E
from ..core import export_engine as X
from ..core.asset_manager import parse_form
from ..core.history import export_issues_csv
from ..core.mapping_engine import Mapping
from ..core.validation import ERROR, validate
from ..gis import layer_manager as L
from ..utils.i18n import T, error_text, tr
from ..workers.tasks import run_task
from .forms_page import status_text
from .mapping_widget import MappingWidget
from .widgets import Banner, Card, ProgressPanel, StepBar, button, hint, item, label, make_table, section

STEPS = ["exp.step1", "exp.step2", "exp.step3", "exp.step4", "exp.step5", "exp.step6", "exp.step7"]


class ExportWizard(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.layer = None
        self.asset = None
        self.form = None
        self.mapping = None
        self.report = None
        self.result = None
        self.journal = None
        self._task = None
        self._resume_fids = None

        root = QVBoxLayout(self)
        root.addWidget(hint(tr("exp.note")))
        self.steps = StepBar([tr(s) for s in STEPS])
        root.addWidget(self.steps)
        self.banner = Banner()
        root.addWidget(self.banner)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.progress = ProgressPanel()
        self.progress.cancel_requested.connect(self._cancel)
        root.addWidget(self.progress)
        nav = QHBoxLayout()
        self.resume_btn = button(tr("exp.resume"), "link", self.resume_dialog)
        nav.addWidget(self.resume_btn)
        nav.addStretch(1)
        self.back_btn = button(tr("btn.back"), "", self.back)
        self.next_btn = button(tr("btn.next"), "primary", self.next)
        nav.addWidget(self.back_btn)
        nav.addWidget(self.next_btn)
        root.addLayout(nav)

        self._build_layer_step()
        self._build_form_step()
        self.mapping_widget = MappingWidget(ctx)
        self.mapping_widget.changed.connect(self._update_nav)
        self.stack.addWidget(self.mapping_widget)
        self._build_validation_step()
        self._build_preview_step()
        self._build_confirm_step()
        self._build_report_step()
        ctx.forms_changed.connect(self._fill_forms)
        self.go(0)

    # ================================================================ étape 1
    def _build_layer_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(label(tr("layer.choose")))
        self.layer_combo = QgsMapLayerComboBox()
        self.layer_combo.setFilters(QgsMapLayerProxyModel.VectorLayer)
        self.layer_combo.layerChanged.connect(self._on_layer)
        row.addWidget(self.layer_combo, 1)
        lay.addLayout(row)
        cards = QGridLayout()
        self.c_geom = Card(tr("layer.geometry"), "–", "layer")
        self.c_crs = Card(tr("layer.crs"), "–", "globe", "#1F6FB2")
        self.c_count = Card(tr("layer.count"), "–", "table", "#1F6FB2")
        self.c_prov = Card(tr("layer.provider"), "–", "database")
        for i, c in enumerate((self.c_geom, self.c_crs, self.c_count, self.c_prov)):
            cards.addWidget(c, 0, i)
        lay.addLayout(cards)
        self.reproj_hint = hint("")
        lay.addWidget(self.reproj_hint)
        self.mode_group = QButtonGroup(self)
        self.r_all = QRadioButton(tr("layer.mode_all"))
        self.r_sel = QRadioButton(tr("layer.mode_selected", n=0))
        self.r_exp = QRadioButton(tr("layer.mode_expression"))
        for i, r in enumerate((self.r_all, self.r_sel, self.r_exp)):
            self.mode_group.addButton(r, i)
            lay.addWidget(r)
        self.r_all.setChecked(True)
        self.expr = QgsExpressionLineEdit()
        self.expr.setEnabled(False)
        self.r_exp.toggled.connect(self.expr.setEnabled)
        lay.addWidget(self.expr)
        lay.addWidget(section(tr("layer.preview")))
        self.preview_table = make_table([])
        lay.addWidget(self.preview_table, 1)
        prow = QHBoxLayout()
        prow.addStretch(1)
        prow.addWidget(button(tr("btn.refresh"), "", self._preview))
        lay.addLayout(prow)
        self.stack.addWidget(w)
        self._on_layer(self.layer_combo.currentLayer())

    def _on_layer(self, layer):
        self.layer = layer
        if layer is None:
            for c in (self.c_geom, self.c_crs, self.c_count, self.c_prov):
                c.set_value("–")
            self.reproj_hint.setText(tr("layer.none"))
            self.preview_table.setRowCount(0)
            self._update_nav()
            return
        info = L.describe(layer)
        self.c_geom.set_value(tr(f"geom.{info.geom_kind}") + (tr("layer.multi") if info.multipart else ""))
        self.c_crs.set_value(info.crs or "?", info.crs_name)
        self.c_count.set_value(info.feature_count)
        self.c_prov.set_value(info.storage or info.provider)
        self.r_sel.setText(tr("layer.mode_selected", n=info.selected_count))
        self.r_sel.setEnabled(info.selected_count > 0)
        if info.selected_count > 0 and not self.r_exp.isChecked():
            self.r_sel.setChecked(True)
        elif not info.selected_count and self.r_sel.isChecked():
            self.r_all.setChecked(True)
        self.expr.setLayer(layer)
        self.reproj_hint.setText(tr("layer.reprojection", crs=info.crs) if info.crs and info.crs != "EPSG:4326" else "")
        self.mapping = None
        self._preview()
        self._update_nav()

    def _mode(self):
        return {0: L.MODE_ALL, 1: L.MODE_SELECTED, 2: L.MODE_EXPRESSION}[self.mode_group.checkedId()]

    def _preview(self):
        self.preview_table.setRowCount(0)
        if self.layer is None:
            return
        err = L.check_expression(self.layer, self.expr.expression()) if self._mode() == L.MODE_EXPRESSION else None
        if err:
            self.banner.show_message(tr("layer.expression_invalid", msg=err), "error")
            return
        names = [f.name() for f in self.layer.fields()]
        self.preview_table.setColumnCount(len(names) + 1)
        self.preview_table.setHorizontalHeaderLabels(["fid"] + names)
        try:
            rows = L.preview_rows(self.layer, self._mode(), self.expr.expression(), 50)
        except Exception as exc:
            self.banner.show_message(error_text(exc), "error")
            return
        for fid, attrs in rows:
            r = self.preview_table.rowCount()
            self.preview_table.insertRow(r)
            self.preview_table.setItem(r, 0, item(fid))
            for c, n in enumerate(names, 1):
                v = attrs.get(n)
                self.preview_table.setItem(r, c, item("" if v is None or (hasattr(v, "isNull") and v.isNull()) else v))

    # ================================================================ étape 2
    def _build_form_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(label(tr("imp.form")))
        self.form_combo = QComboBox()
        self.form_combo.currentIndexChanged.connect(self._on_form)
        row.addWidget(self.form_combo, 1)
        lay.addLayout(row)
        grid = QGridLayout()
        self.f_status = Card(tr("forms.col.status"), "–", "form")
        self.f_subs = Card(tr("forms.col.subs"), "–", "upload", "#1F6FB2")
        self.f_owner = Card(tr("forms.col.owner"), "–", "user", "#1F6FB2")
        for i, c in enumerate((self.f_status, self.f_subs, self.f_owner)):
            grid.addWidget(c, 0, i)
        lay.addLayout(grid)
        self.form_banner = Banner()
        lay.addWidget(self.form_banner)
        lay.addStretch(1)
        self.stack.addWidget(w)
        self._fill_forms()

    def _fill_forms(self):
        cur = self.form_combo.currentData()
        self.form_combo.blockSignals(True)
        self.form_combo.clear()
        self.form_combo.addItem("—", None)
        for f in sorted(self.ctx.forms, key=lambda x: x.name.lower()):
            if f.deployed:
                self.form_combo.addItem(f"{f.name}  ({f.submission_count})", f.uid)
        idx = self.form_combo.findData(cur)
        self.form_combo.setCurrentIndex(max(0, idx))
        self.form_combo.blockSignals(False)
        self._on_form()

    def preselect_form(self, uid):
        idx = self.form_combo.findData(uid)
        if idx >= 0:
            self.form_combo.setCurrentIndex(idx)
        self.go(0)

    def _on_form(self, *_):
        uid = self.form_combo.currentData()
        f = self.ctx.form(uid) if uid else None
        self.form_banner.clear_message()
        self.asset, self.form, self.mapping = None, None, None
        if f is None:
            for c in (self.f_status, self.f_subs, self.f_owner):
                c.set_value("–")
        else:
            self.f_status.set_value(status_text(f))
            self.f_subs.set_value(f.submission_count)
            self.f_owner.set_value(f.owner)
            if not f.active:
                self.form_banner.show_message(tr("exp.form_inactive"), "error")
        self._update_nav()

    # ================================================================ étape 4
    def _build_validation_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        grid = QGridLayout()
        self.v_total = Card(tr("layer.count"), "–", "table", "#1F6FB2")
        self.v_valid = Card(tr("exp.valid"), "–", "check")
        self.v_invalid = Card(tr("dash.errors"), "–", "error", "#C0392B")
        self.v_warn = Card(tr("exp.warnings"), "–", "warning", "#B7791F")
        for i, c in enumerate((self.v_total, self.v_valid, self.v_invalid, self.v_warn)):
            grid.addWidget(c, 0, i)
        lay.addLayout(grid)
        self.v_summary = label("", wrap=True)
        lay.addWidget(self.v_summary)
        row = QHBoxLayout()
        self.only_errors = QCheckBox(tr("exp.only_errors"))
        self.only_errors.toggled.connect(self._fill_issues)
        row.addWidget(self.only_errors)
        row.addStretch(1)
        row.addWidget(button(tr("exp.save_issues"), "", self._save_issues))
        lay.addLayout(row)
        self.issues = make_table([tr("exp.col.fid"), tr("exp.col.level"), tr("exp.col.question"),
                                  tr("exp.col.problem"), tr("exp.col.value"), tr("exp.col.advice")], sortable=True)
        self.issues.setColumnWidth(2, 170)
        self.issues.setColumnWidth(3, 330)
        lay.addWidget(self.issues, 1)
        self.stack.addWidget(w)

    def _run_validation(self):
        self.report = None
        self._update_nav()
        if self.layer is None or self.mapping is None:
            return
        fids = self._resume_fids
        if fids is not None:
            prep = L.prepare_source(self.layer, L.MODE_ALL)
            prep.request.setFilterFids([int(f) for f in fids])
        else:
            prep = L.prepare_source(self.layer, self._mode(), self.expr.expression())
        mapping = self.mapping
        check = bool(self.ctx.setting("check_constraints"))
        self.progress.start(tr("exp.validating"), busy=True)

        def work(task):
            records = []
            for rec in L.iter_records(prep, task.isCanceled):
                records.append(rec)
            if task.isCanceled():
                raise E.KoboError(E.CANCELLED)
            return validate(records, mapping, check)

        def done(rep):
            self.progress.finish()
            self.report = rep
            self._show_validation()
            self._update_nav()

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")

        self._task = run_task(tr("exp.validating"), work, done, fail)

    def _show_validation(self):
        rep = self.report
        self.v_total.set_value(rep.total)
        self.v_valid.set_value(rep.valid_count)
        self.v_invalid.set_value(rep.invalid_count)
        self.v_warn.set_value(rep.warning_count)
        text = tr("exp.val_summary", total=rep.total, valid=rep.valid_count, invalid=rep.invalid_count,
                  warn=rep.warning_count)
        if rep.mapping_errors:
            self.banner.show_message(tr("exp.val_mapping_blocked"), "error")
        elif rep.valid_count == 0:
            self.banner.show_message(tr("exp.val_none_valid"), "error")
        elif rep.invalid_count:
            self.banner.show_message(text, "warning")
        else:
            self.banner.show_message(text, "success")
        # Le résumé chiffré n'est répété sous les cartes que si le bandeau affiche autre chose.
        blocked = bool(rep.mapping_errors) or rep.valid_count == 0
        self.v_summary.setText(text if blocked else "")
        self.v_summary.setVisible(blocked)
        self._fill_issues()

    def _issue_rows(self):
        rows = []
        if not self.report:
            return rows
        qmap = self.form.by_xpath() if self.form else {}
        for r in self.report.results:
            for i in r.issues:
                q = qmap.get(i.xpath)
                adv_key = f"advice.{i.code}"
                advice = tr(adv_key, hint=i.hint) if adv_key in T else (i.hint or "")
                rows.append({"fid": r.fid, "level": i.level, "question": q.label if q else i.xpath,
                             "code": tr(f"issue.{i.code}"), "value": "" if i.value is None else str(i.value),
                             "hint": advice})
        return rows

    def _fill_issues(self, *_):
        self.issues.setSortingEnabled(False)
        self.issues.setRowCount(0)
        for row in self._issue_rows():
            if self.only_errors.isChecked() and row["level"] != ERROR:
                continue
            r = self.issues.rowCount()
            if r >= 5000:
                break
            self.issues.insertRow(r)
            color = "#C0392B" if row["level"] == ERROR else "#B7791F"
            self.issues.setItem(r, 0, item(row["fid"]))
            self.issues.setItem(r, 1, item(tr(f"level.{row['level']}"), color=color))
            self.issues.setItem(r, 2, item(row["question"]))
            self.issues.setItem(r, 3, item(row["code"]))
            self.issues.setItem(r, 4, item(row["value"]))
            self.issues.setItem(r, 5, item(row["hint"]))
        self.issues.setSortingEnabled(True)

    def _save_issues(self):
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("exp.save_issues"),
                                              os.path.join(self.ctx.default_output_dir(), "validation.csv"), "CSV (*.csv)")
        if path:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            export_issues_csv(self._issue_rows(), path)
            self.banner.show_message(tr("rep.saved", path=path), "success")

    # ================================================================ étape 5
    def _build_preview_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(hint(tr("exp.preview_intro")))
        self.json_view = QPlainTextEdit()
        self.json_view.setReadOnly(True)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.json_view.setFont(f)
        lay.addWidget(self.json_view, 1)
        self.stack.addWidget(w)

    def _show_preview(self):
        from ..core.validation import build_submission
        out = []
        for r in self.report.results:
            if not r.valid:
                continue
            out.append({"id": self.form.id_string,
                        "submission": build_submission(r.values, "uuid:…", self.form.version,
                                                      formhub_uuid=self.form.formhub_uuid)})
            if len(out) >= 20:
                break
        self.json_view.setPlainText(json.dumps(out, ensure_ascii=False, indent=2))

    # ================================================================ étape 6
    def _build_confirm_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.confirm_text = label("", wrap=True)
        f = self.confirm_text.font()
        f.setPointSize(f.pointSize() + 1)
        self.confirm_text.setFont(f)
        lay.addWidget(self.confirm_text)
        self.dry = QCheckBox(tr("exp.dry_run"))
        self.dry.toggled.connect(self._update_nav)
        lay.addWidget(self.dry)
        row = QHBoxLayout()
        self.wb_check = QCheckBox(tr("exp.write_back"))
        self.wb_field = QComboBox()
        self.wb_field.setEnabled(False)
        self.wb_check.toggled.connect(self.wb_field.setEnabled)
        row.addWidget(self.wb_check)
        row.addWidget(self.wb_field)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(hint(tr("exp.write_back_note")))
        lay.addStretch(1)
        self.stack.addWidget(w)

    def _show_confirm(self):
        acc = self.ctx.account
        valid = self.report.valid_count
        if self.journal is not None:  # reprise : seules les entités restantes comptent
            valid = sum(1 for r in self.report.results if r.valid)
        self.confirm_text.setText(tr("exp.confirm_text", n=valid, form=self.form.name,
                                     server=acc.server_url if acc else "", invalid=self.report.invalid_count))
        self.wb_field.clear()
        if self.layer is not None:
            for f in self.layer.fields():
                if L.field_family(f) == "text":
                    self.wb_field.addItem(f.name())
        self.wb_check.setEnabled(self.wb_field.count() > 0)

    # ================================================================ étape 7
    def _build_report_step(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        grid = QGridLayout()
        self.r_sent = Card(tr("dash.sent"), "–", "upload")
        self.r_dup = Card(tr("exp.dups"), "–", "check", "#1F6FB2")
        self.r_failed = Card(tr("dash.errors"), "–", "error", "#C0392B")
        self.r_skipped = Card(tr("exp.skipped"), "–", "warning", "#B7791F")
        for i, c in enumerate((self.r_sent, self.r_dup, self.r_failed, self.r_skipped)):
            grid.addWidget(c, 0, i)
        lay.addLayout(grid)
        self.r_text = label("", wrap=True)
        lay.addWidget(self.r_text)
        self.r_errors = make_table([tr("exp.col.fid"), tr("exp.col.problem"), tr("rep.col.details")])
        lay.addWidget(self.r_errors, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("exp.new"), "primary", self.reset))
        row.addWidget(button(tr("exp.open_form"), "secondary", self._open_in_kobo))
        row.addStretch(1)
        lay.addLayout(row)
        self.stack.addWidget(w)

    # ================================================================ navigation
    def go(self, idx):
        self.stack.setCurrentIndex(idx)
        self.steps.set_current(idx)
        if idx != 3:
            self.banner.clear_message()
        self._update_nav()

    def back(self):
        i = self.stack.currentIndex()
        if i > 0 and i < 6:
            self.go(i - 1)

    def next(self):
        i = self.stack.currentIndex()
        if i == 0:
            if self.layer is None:
                self.banner.show_message(tr("common.choose_layer"), "warning")
                return
            if self._mode() == L.MODE_EXPRESSION:
                err = L.check_expression(self.layer, self.expr.expression())
                if err:
                    self.banner.show_message(tr("layer.expression_invalid", msg=err), "error")
                    return
            self._resume_fids, self.journal = None, None
            self.go(1)
        elif i == 1:
            self._load_form_then_map()
        elif i == 2:
            self.go(3)
            self._run_validation()
        elif i == 3:
            self._show_preview()
            self.go(4)
        elif i == 4:
            self._show_confirm()
            self.go(5)
        elif i == 5:
            self._send()

    def _update_nav(self, *_):
        i = self.stack.currentIndex()
        busy = self.progress.isVisible()
        self.back_btn.setVisible(0 < i < 6)
        self.back_btn.setEnabled(not busy)
        self.next_btn.setVisible(i < 6)
        ok = not busy
        if i == 0:
            ok = ok and self.layer is not None
        elif i == 1:
            ok = ok and bool(self.form_combo.currentData()) and self.ctx.connected
        elif i == 2:
            ok = ok and not self.mapping_widget.is_blocking()
        elif i == 3:
            ok = ok and self.report is not None and self.report.can_send()
        self.next_btn.setEnabled(bool(ok))
        if i == 5:
            self.next_btn.setText(tr("exp.run_dry") if self.dry.isChecked() else tr("exp.send"))
        else:
            self.next_btn.setText(tr("btn.next"))

    def _load_form_then_map(self):
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "warning")
            return
        uid = self.form_combo.currentData()
        client = self.ctx.new_client()
        self.progress.start(tr("forms.loading_detail"), busy=True, cancelable=False)
        self._update_nav()

        def done(asset):
            self.progress.finish()
            self.ctx.asset_cache[uid] = asset
            self.asset = asset
            self.form = parse_form(asset, self.ctx.setting("form_language") or None)
            perms = client.user_permissions(asset, self.ctx.username)
            if not asset.get("has_deployment"):
                self.banner.show_message(tr("exp.form_not_deployed"), "error")
                self._update_nav()
                return
            if not asset.get("deployment__active", True):
                self.banner.show_message(tr("exp.form_inactive"), "error")
                self._update_nav()
                return
            if "add_submissions" not in perms:
                self.banner.show_message(tr("exp.no_add_permission"), "error")
                self._update_nav()
                return
            # adresse KoboCAT réelle (serveurs privés)
            kc = client.discover_kc_url(asset)
            if self.ctx.account and kc and kc != self.ctx.account.kc_url:
                self.ctx.account.kc_url = kc
                self.ctx.accounts.update(self.ctx.account)
            info = L.describe(self.layer)
            self.mapping = Mapping(self.form, info.fields, info.geom_kind).auto_map()
            self.mapping_widget.set_mapping(self.mapping, self.layer.name())
            self.go(2)

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")
            self._update_nav()

        run_task(tr("forms.loading_detail"), lambda t: client.get_asset(uid), done, fail)

    # ================================================================ envoi
    def _send(self):
        dry = self.dry.isChecked()
        if not dry:
            msg = self.confirm_text.text()
            if QMessageBox.question(self, "KoboConnector", msg + "\n\n" + tr("exp.send") + " ?") != QMessageBox.Yes:
                return
        client = self.ctx.new_client()
        kc = self.ctx.account.kc_url if self.ctx.account else ""
        if kc:
            client.kc_url = kc
        owner = (self.asset or {}).get("owner__username") or self.ctx.username
        if self.journal is None or dry:
            self.journal = X.ExportJournal.create(
                self.ctx.journal_dir, self.form.uid, self.form.id_string, self.form.version, owner,
                self.layer.name(), self.layer.publicSource(), [r.fid for r in self.report.results], persist=not dry,
                formhub_uuid=self.form.formhub_uuid)
            self.journal.data["mapping"] = self.mapping.to_template(self.layer.name())
            self.journal.data["layer_id"] = self.layer.id()
            self.journal.save()
        journal, report = self.journal, self.report
        delay = self.ctx.setting("delay_ms") / 1000.0
        self.progress.start(tr("exp.sending", done=0, total=report.valid_count))
        self._update_nav()

        def work(task):
            client.cancelled = task.isCanceled
            return X.run_export(client, report, journal, dry_run=dry, delay_s=delay,
                                progress=lambda a, b: task.setProgress(100.0 * a / max(1, b)),
                                cancelled=task.isCanceled)

        def done(res):
            self.progress.finish()
            self.result = res
            self._show_report(res)
            self.go(6)

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")
            self._update_nav()

        self._task = run_task(tr("exp.send"), work, done, fail,
                              on_progress=lambda p: self.progress.set_progress(p))

    def _show_report(self, res):
        self.r_sent.set_value(res.sent)
        self.r_dup.set_value(res.duplicates)
        self.r_failed.set_value(res.failed)
        self.r_skipped.set_value(res.skipped)
        s = round(res.duration_s, 1)
        if res.dry_run:
            text = tr("exp.report_dry", sent=res.sent, skipped=res.skipped)
            level = "info"
        else:
            text = tr("exp.report_ok", sent=res.sent, dup=res.duplicates, failed=res.failed, skipped=res.skipped, s=s)
            level = "success" if not res.failed and not res.stopped else "warning"
        if res.stopped:
            reason = tr(f"error.{res.stopped}")
            text += "\n" + tr("exp.stopped", reason=reason)
            level = "error" if res.stopped != E.CANCELLED else "warning"
        self.r_text.setText(text)
        self.banner.show_message(text, level)
        self.r_errors.setRowCount(0)
        for e in res.errors:
            r = self.r_errors.rowCount()
            self.r_errors.insertRow(r)
            self.r_errors.setItem(r, 0, item(e.get("fid")))
            self.r_errors.setItem(r, 1, item(tr(f"error.{e.get('code')}")))
            self.r_errors.setItem(r, 2, item(e.get("detail", "")))
        # écriture des identifiants dans la couche
        if not res.dry_run and self.wb_check.isChecked() and res.sent_ids and self.layer is not None:
            n = L.write_back_ids(self.layer, self.wb_field.currentText(), res.sent_ids)
            self.r_text.setText(text + "\n" + tr("exp.wrote_ids", n=n, field=self.wb_field.currentText()))
        self.ctx.add_history("export", form=self.form.name if self.form else "", layer=self.layer.name() if self.layer else "",
                             ok=not res.stopped and not res.failed, dry_run=res.dry_run,
                             counts={"selected": res.selected, "valid": res.valid, "invalid": res.invalid,
                                     "sent": res.sent, "duplicates": res.duplicates, "failed": res.failed},
                             duration_s=res.duration_s,
                             message=(res.stopped + ": " + res.stopped_detail) if res.stopped else "")
        if res.dry_run:
            self.journal = None

    def _cancel(self):
        if self._task:
            self._task.cancel()

    def _open_in_kobo(self):
        acc = self.ctx.account
        if acc and self.form:
            webbrowser.open(f"{acc.server_url}/#/forms/{self.form.uid}/data/table")

    def reset(self):
        self.report = self.result = self.journal = None
        self._resume_fids = None
        self.dry.setChecked(False)
        self.go(0)

    # ================================================================ reprise
    def resume_dialog(self):
        pending = X.ExportJournal.unfinished(self.ctx.journal_dir)
        if not pending:
            QMessageBox.information(self, tr("exp.resume_title"), tr("exp.resume_none"))
            return
        labels = [f"{j.data['created'][:16]} · {j.data.get('layer_name')} → {j.data.get('id_string')} "
                  f"({len(j.pending_fids())})" for j in pending]
        choice, ok = QInputDialog.getItem(self, tr("exp.resume_title"), tr("exp.resume_title"), labels, 0, False)
        if not ok:
            return
        j = pending[labels.index(choice)]
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "warning")
            return
        layer = QgsProject.instance().mapLayer(j.data.get("layer_id") or "")
        if layer is None:
            layer = next((l for l in L.vector_layers() if l.publicSource() == j.data.get("layer_source")), None)
        if layer is None:
            self.banner.show_message(tr("exp.resume_layer_missing", layer=j.data.get("layer_name")), "error")
            return
        self.layer_combo.setLayer(layer)
        uid = j.data["form_uid"]
        client = self.ctx.new_client()
        self.progress.start(tr("forms.loading_detail"), busy=True, cancelable=False)

        def done(asset):
            self.progress.finish()
            self.asset = asset
            self.form = parse_form(asset, self.ctx.setting("form_language") or None)
            info = L.describe(layer)
            self.mapping = Mapping(self.form, info.fields, info.geom_kind)
            self.mapping.apply_template(j.data.get("mapping") or {"entries": []})
            self.mapping_widget.set_mapping(self.mapping, layer.name())
            idx = self.form_combo.findData(uid)
            if idx >= 0:
                self.form_combo.blockSignals(True)
                self.form_combo.setCurrentIndex(idx)
                self.form_combo.blockSignals(False)
            self.journal = j
            self._resume_fids = j.pending_fids()
            self.go(3)
            self._run_validation()

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")

        run_task(tr("forms.loading_detail"), lambda t: client.get_asset(uid), done, fail)
