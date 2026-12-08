"""Page Import : soumissions Kobo -> couche GeoPackage."""

import os

from qgis.core import QgsProject, QgsVectorLayer
from qgis.gui import QgsFileWidget
from qgis.PyQt.QtCore import QDate
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFormLayout, QGroupBox, QHBoxLayout,
                                 QLineEdit, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import operations as ops
from ..core import import_engine as ie
from ..core.asset_manager import parse_form
from ..gis import gpkg_writer as G
from ..utils.i18n import error_text, tr
from ..workers.tasks import run_task
from .widgets import Banner, ProgressPanel, button, label


class ImportPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._task = None
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        top = QFormLayout()
        self.form_combo = QComboBox()
        self.form_combo.currentIndexChanged.connect(self._on_form)
        top.addRow(tr("imp.form"), self.form_combo)
        root.addLayout(top)

        # --- filtres
        fbox = QGroupBox(tr("imp.filters"))
        fl = QFormLayout(fbox)
        drow = QHBoxLayout()
        self.use_dates = QCheckBox(tr("imp.use_dates"))
        self.d_from = QDateEdit(QDate.currentDate().addMonths(-1))
        self.d_to = QDateEdit(QDate.currentDate())
        for d in (self.d_from, self.d_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
            d.setEnabled(False)
            self.use_dates.toggled.connect(d.setEnabled)
        drow.addWidget(self.use_dates)
        drow.addWidget(label(tr("imp.date_from")))
        drow.addWidget(self.d_from)
        drow.addWidget(label(tr("imp.date_to")))
        drow.addWidget(self.d_to)
        drow.addStretch(1)
        fl.addRow(drow)
        irow = QHBoxLayout()
        self.use_ids = QCheckBox(tr("imp.use_ids"))
        self.ids = QLineEdit()
        self.ids.setPlaceholderText(tr("imp.ids_hint"))
        self.ids.setEnabled(False)
        self.use_ids.toggled.connect(self.ids.setEnabled)
        irow.addWidget(self.use_ids)
        irow.addWidget(self.ids, 1)
        fl.addRow(irow)
        self.validation = QComboBox()
        for key, uid in (("imp.val_any", ""), ("imp.val_approved", "validation_status_approved"),
                         ("imp.val_not_approved", "validation_status_not_approved"),
                         ("imp.val_on_hold", "validation_status_on_hold")):
            self.validation.addItem(tr(key), uid)
        fl.addRow(tr("imp.validation"), self.validation)
        self.max_items = QSpinBox()
        self.max_items.setRange(0, 1000000)
        fl.addRow(tr("imp.max"), self.max_items)
        crow = QHBoxLayout()
        self.count_btn = button(tr("imp.count_btn"), "", self._count)
        self.count_lbl = label("", "Hint")
        crow.addWidget(self.count_btn)
        crow.addWidget(self.count_lbl, 1)
        fl.addRow(crow)
        root.addWidget(fbox)

        # --- sortie
        obox = QGroupBox(tr("imp.output"))
        ol = QFormLayout(obox)
        self.geom = QComboBox()
        ol.addRow(tr("imp.geometry"), self.geom)
        self.labels = QCheckBox(tr("imp.labels"))
        self.media = QCheckBox(tr("imp.media"))
        ol.addRow("", self.labels)
        ol.addRow("", self.media)
        self.path = QgsFileWidget()
        self.path.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.path.setFilter("GeoPackage (*.gpkg)")
        ol.addRow(tr("imp.output"), self.path)
        self.layer_name = QLineEdit()
        ol.addRow(tr("imp.layer_name"), self.layer_name)
        self.add_project = QCheckBox(tr("imp.add_to_project"))
        self.add_project.setChecked(True)
        ol.addRow("", self.add_project)
        root.addWidget(obox)
        root.addStretch(1)

        self.banner = Banner()
        outer.addWidget(self.banner)
        self.progress = ProgressPanel()
        self.progress.cancel_requested.connect(self._cancel)
        outer.addWidget(self.progress)
        brow = QHBoxLayout()
        brow.addStretch(1)
        self.run_btn = button(tr("imp.run"), "primary", self._run)
        brow.addWidget(self.run_btn)
        outer.addLayout(brow)
        ctx.forms_changed.connect(self._fill_forms)
        self._fill_forms()

    # ------------------------------------------------------------------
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

    def _on_form(self, *_):
        uid = self.form_combo.currentData()
        self.count_lbl.clear()
        self.geom.clear()
        self.geom.addItem(tr("imp.geo_auto"), "auto")
        self.run_btn.setEnabled(bool(uid) and self.ctx.connected)
        if not uid:
            return
        f = self.ctx.form(uid)
        name = ops.safe_name(f.name if f else uid)
        self.layer_name.setText(name)
        self.path.setFilePath(os.path.join(self.ctx.default_output_dir(), f"{name}.gpkg"))
        if uid in self.ctx.asset_cache:
            self._fill_geo(self.ctx.asset_cache[uid])
        elif self.ctx.connected:
            client = self.ctx.new_client()

            def done(asset):
                self.ctx.asset_cache[uid] = asset
                if self.form_combo.currentData() == uid:
                    self._fill_geo(asset)

            run_task(tr("forms.loading_detail"), lambda t: client.get_asset(uid), done,
                     lambda e: self.banner.show_message(error_text(e), "error"))

    def _fill_geo(self, asset):
        form = parse_form(asset, self.ctx.setting("form_language") or None)
        self.geom.clear()
        self.geom.addItem(tr("imp.geo_auto"), "auto")
        for q in form.geo_questions():
            self.geom.addItem(f"{q.label} ({q.type})", q.xpath)
        self.geom.addItem(tr("imp.geo_location"), ie.GEOLOCATION)
        self.geom.addItem(tr("imp.geo_none"), "none")

    def _query(self):
        ids = None
        if self.use_ids.isChecked():
            ids = ie.parse_id_list(self.ids.text())  # ValueError si illisible
        d_from = self.d_from.date().toString("yyyy-MM-dd") if self.use_dates.isChecked() else None
        d_to = self.d_to.date().toString("yyyy-MM-dd") if self.use_dates.isChecked() else None
        return ie.build_query(d_from, d_to, ids=ids, validation=self.validation.currentData() or None)

    def _count(self):
        uid = self.form_combo.currentData()
        if not uid or not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection") if not self.ctx.connected else tr("common.choose_form"), "warning")
            return
        try:
            query = self._query()
        except ValueError:
            self.banner.show_message(tr("imp.ids_invalid"), "warning")
            return
        client = self.ctx.new_client()
        self.count_lbl.setText(tr("common.loading"))
        run_task("count", lambda t: client.count_submissions(uid, query),
                 lambda n: self.count_lbl.setText(tr("imp.count_result", n=n)),
                 lambda e: (self.count_lbl.clear(), self.banner.show_message(error_text(e), "error")))

    def _project_layers_for(self, path, layer_name):
        src = os.path.normcase(os.path.abspath(path))
        out = []
        for lyr in QgsProject.instance().mapLayers().values():
            p, n = G.split_uri(lyr.source())
            if p and os.path.normcase(os.path.abspath(p)) == src and (n == layer_name or not n):
                out.append(lyr)
        return out

    def _run(self):
        uid = self.form_combo.currentData()
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "warning")
            return
        if not uid:
            self.banner.show_message(tr("common.choose_form"), "warning")
            return
        path = self.path.filePath().strip()
        if not path:
            self.banner.show_message(tr("imp.no_path"), "warning")
            return
        if not path.lower().endswith(".gpkg"):
            path += ".gpkg"
        layer_name = ops.safe_name(self.layer_name.text() or "kobo")
        try:
            query = self._query()
        except ValueError:
            self.banner.show_message(tr("imp.ids_invalid"), "warning")
            return
        existing = self._project_layers_for(path, layer_name)
        if any(lyr.isEditable() for lyr in existing):
            self.banner.show_message(tr("imp.layer_open_edit", layer=layer_name), "error")
            return
        if os.path.exists(path) and layer_name in self._gpkg_layers(path):
            if QMessageBox.question(self, "KoboConnector", tr("imp.overwrite", layer=layer_name)) != QMessageBox.StandardButton.Yes:
                return
            for lyr in existing:
                QgsProject.instance().removeMapLayer(lyr.id())
        opts = ie.ImportOptions(geometry=self.geom.currentData() or "auto", label_values=self.labels.isChecked())
        client = self.ctx.new_client()
        client.timeout = max(client.timeout, 120)
        with_media = self.media.isChecked()
        max_items = self.max_items.value() or None
        lang = self.ctx.setting("form_language") or None
        acc_id = self.ctx.account.id if self.ctx.account else ""
        page_size = self.ctx.setting("page_size")
        form_name = self.form_combo.currentText()
        self.banner.clear_message()
        self.progress.start(tr("imp.running"))
        self.run_btn.setEnabled(False)

        def work(task):
            client.cancelled = task.isCanceled
            return ops.do_import(client, uid, path, layer_name, options=opts, query=query, max_items=max_items,
                                 with_media=with_media, language=lang, account_id=acc_id,
                                 progress=task.setProgress, cancelled=task.isCanceled, page_size=page_size)

        def done(res):
            self.progress.finish()
            self.run_btn.setEnabled(True)
            lines = [tr("imp.done", n=res.count, layer=res.layer_name, path=res.path, s=round(res.duration_s, 1))]
            if with_media:
                lines.append(tr("imp.media_done", ok=res.media_downloaded, failed=res.media_failed))
            for code, n in res.warnings.items():
                lines.append(tr(f"imp.warn.{code}", n=n))
            self.banner.show_message("\n".join(lines), "warning" if res.warnings else "success")
            if self.add_project.isChecked():
                lyr = QgsVectorLayer(res.uri, res.layer_name, "ogr")
                if lyr.isValid():
                    QgsProject.instance().addMapLayer(lyr)
            self.ctx.add_history("import", form=form_name, layer=res.layer_name,
                                 counts={"imported": res.count, "media": res.media_downloaded,
                                         "failed": res.media_failed},
                                 duration_s=res.duration_s, message=res.path)

        def fail(exc):
            self.progress.finish()
            self.run_btn.setEnabled(True)
            self.banner.show_message(error_text(exc), "error")
            self.ctx.add_history("import", form=form_name, layer=layer_name, ok=False, message=str(exc))

        self._task = run_task(tr("imp.running"), work, done, fail, on_progress=self.progress.set_progress)

    @staticmethod
    def _gpkg_layers(path):
        lyr = QgsVectorLayer(path, "probe", "ogr")
        if not lyr.isValid():
            return []
        return [s.split("!!::!!")[1] for s in lyr.dataProvider().subLayers() if "!!::!!" in s]

    def _cancel(self):
        if self._task:
            self._task.cancel()
