"""Page Publication : version publique d'une couche (champs retirés, positions généralisées),
carte web autonome, vue temporelle dans QGIS, export PostGIS et PMTiles."""

import datetime as dt
import os
import re

from qgis.core import Qgis, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import QSize, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                                 QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QScrollArea,
                                 QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from ..core import privacy as P
from ..core import webmap as W
from ..gis import gpkg_writer as G
from ..gis import publish as PU
from ..utils.i18n import error_text, language, tr
from ..utils.logger import log
from .widgets import Banner, button, hint, item, label, make_table, section

MODES = [(P.MODE_GRID, "pub.mode.grid"), (P.MODE_JITTER, "pub.mode.jitter"),
         (P.MODE_AGGREGATE, "pub.mode.aggregate"), (P.MODE_EXACT, "pub.mode.exact")]
WEB_TEXTS = ["layers", "legend", "until", "play", "pause", "count", "made_with", "osm"]


def vector_layers():
    return [lyr for lyr in QgsProject.instance().mapLayers().values()
            if isinstance(lyr, QgsVectorLayer) and lyr.isValid() and lyr.isSpatial()]


def layer_meta(lyr) -> dict:
    """Métadonnées KoboConnector (types de questions) si la couche vient d'un import."""
    if lyr.providerType() != "ogr":
        return {}
    path, name = G.split_uri(lyr.source())
    if not path.lower().endswith(".gpkg") or not name:
        return {}
    try:
        return G.load_meta(path, name) or {}
    except Exception:
        return {}


def safe_name(text: str) -> str:
    """Nom de table ou de fichier : minuscules, chiffres et soulignés."""
    import unicodedata
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return (t or "kobo")[:60]


class PublishPage(QWidget):
    def sizeHint(self):
        hint_ = super().sizeHint()
        return QSize(hint_.width(), min(hint_.height(), 560))

    def hasHeightForWidth(self):
        # les textes à la ligne ne doivent pas étirer la fenêtre (voir MonitorPage)
        return False

    def heightForWidth(self, width):
        return -1

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._layers = []
        self._infos = []
        self.last_html = ""
        root = QVBoxLayout(self)
        root.addWidget(hint(tr("pub.intro")))
        row = QHBoxLayout()
        row.addWidget(label(tr("pub.source")))
        self.layer_combo = QComboBox()
        self.layer_combo.currentIndexChanged.connect(self._layer_changed)
        row.addWidget(self.layer_combo, 1)
        row.addWidget(button(tr("btn.refresh"), "", self.reload_layers, "refresh"))
        root.addLayout(row)
        self.banner = Banner()
        root.addWidget(self.banner)

        # ---------------------------------------------------------- colonne gauche : ce qui sort
        left = QVBoxLayout()
        left.addWidget(section(tr("pub.fields")))
        left.addWidget(hint(tr("pub.fields_note")))
        self.fields = QListWidget()
        self.fields.setMinimumHeight(120)
        left.addWidget(self.fields)
        frow = QHBoxLayout()
        frow.addWidget(button(tr("pub.check_all"), "", lambda: self._check_fields(True)))
        frow.addWidget(button(tr("pub.suggested"), "", lambda: self._check_fields(None)))
        frow.addStretch(1)
        left.addLayout(frow)

        left.addWidget(section(tr("pub.positions")))
        form = QFormLayout()
        self.mode_combo = QComboBox()
        for key, tkey in MODES:
            self.mode_combo.addItem(tr(tkey), key)
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(ctx.setting("pub_mode"))))
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.distance = QSpinBox()
        self.distance.setRange(10, 50000)
        self.distance.setSingleStep(50)
        self.distance.setSuffix(" m")
        self.distance.setValue(int(ctx.setting("pub_distance_m")))
        self.min_count = QSpinBox()
        self.min_count.setRange(1, 1000)
        self.min_count.setValue(int(ctx.setting("pub_min_count")))
        self.time_combo = QComboBox()
        self.time_combo.currentIndexChanged.connect(self._time_changed)
        form.addRow(tr("pub.mode"), self.mode_combo)
        form.addRow(tr("pub.distance"), self.distance)
        form.addRow(tr("pub.min_count"), self.min_count)
        form.addRow(tr("pub.time_field"), self.time_combo)
        left.addLayout(form)
        self.mode_note = hint("")
        left.addWidget(self.mode_note)
        prow = QHBoxLayout()
        prow.addStretch(1)
        prow.addWidget(button(tr("pub.preview"), "secondary", self.add_preview))
        left.addLayout(prow)
        left.addStretch(1)

        # ---------------------------------------------------------- colonne droite : où publier
        right = QVBoxLayout()
        right.addWidget(section(tr("pub.webmap")))
        right.addWidget(hint(tr("pub.webmap_note")))
        wform = QFormLayout()
        self.title_edit = QLineEdit()
        self.title_edit.textEdited.connect(lambda *_: self.title_edit.setProperty("auto", False))
        self.zones_combo = QComboBox()
        self.basemap = QCheckBox(tr("pub.basemap"))
        self.basemap.setChecked(True)
        wform.addRow(tr("pub.title"), self.title_edit)
        wform.addRow(tr("pub.zones"), self.zones_combo)
        wform.addRow("", self.basemap)
        right.addLayout(wform)
        wrow = QHBoxLayout()
        wrow.addStretch(1)
        self.open_btn = button(tr("pub.open_map"), "", self.open_map)
        self.open_btn.setEnabled(False)
        wrow.addWidget(self.open_btn)
        wrow.addWidget(button(tr("pub.export_html"), "primary", lambda: self.export_html()))
        right.addLayout(wrow)

        right.addWidget(section(tr("pub.time")))
        right.addWidget(hint(tr("pub.time_note")))
        trow = QHBoxLayout()
        trow.addStretch(1)
        trow.addWidget(button(tr("pub.time_off"), "", self.disable_time))
        self.time_btn = button(tr("pub.time_on"), "secondary", self.enable_time)
        trow.addWidget(self.time_btn)
        right.addLayout(trow)
        self.days = make_table([tr("pub.col.day"), tr("pub.col.count"), tr("pub.col.total")])
        self.days.setColumnWidth(0, 140)
        self.days.setColumnWidth(1, 120)
        self.days.setMinimumHeight(110)
        right.addWidget(self.days)

        right.addWidget(section(tr("pub.postgis")))
        right.addWidget(hint(tr("pub.postgis_note")))
        pform = QFormLayout()
        self.conn_combo = QComboBox()
        self.schema_edit = QLineEdit("public")
        self.table_edit = QLineEdit()
        pform.addRow(tr("pub.connection"), self.conn_combo)
        pform.addRow(tr("pub.schema"), self.schema_edit)
        pform.addRow(tr("pub.table"), self.table_edit)
        right.addLayout(pform)
        grow = QHBoxLayout()
        grow.addStretch(1)
        self.pg_btn = button(tr("pub.send_postgis"), "secondary", lambda: self.send_postgis())
        grow.addWidget(self.pg_btn)
        right.addLayout(grow)

        right.addWidget(section(tr("pub.pmtiles")))
        right.addWidget(hint(tr("pub.pmtiles_note")))
        zrow = QHBoxLayout()
        zrow.addWidget(label(tr("pub.zoom")))
        self.zmin = QSpinBox()
        self.zmin.setRange(0, 22)
        self.zmin.setValue(4)
        self.zmax = QSpinBox()
        self.zmax.setRange(0, 22)
        self.zmax.setValue(14)
        zrow.addWidget(self.zmin)
        zrow.addWidget(self.zmax)
        zrow.addStretch(1)
        right.addLayout(zrow)
        brow = QHBoxLayout()
        brow.addStretch(1)
        self.pm_btn = button(tr("pub.export_pmtiles"), "secondary", lambda: self.export_pmtiles())
        brow.addWidget(self.pm_btn)
        right.addLayout(brow)
        right.addStretch(1)

        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(18)
        for col, lay, name in ((0, left, "PublishLeft"), (1, right, "PublishRight")):
            w = QWidget()
            w.setLayout(lay)
            lay.setContentsMargins(0, 0, 6, 0)
            w.setObjectName(name)
            w.setStyleSheet(f"#{name} {{ background: transparent; }}")
            scroll = QScrollArea()             # deux colonnes défilantes : la fenêtre garde sa taille
            scroll.setWidget(w)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
            scroll.setStyleSheet("QScrollArea { background: transparent; }")
            scroll.viewport().setAutoFillBackground(False)
            grid.addWidget(scroll, 0, col)
        root.addLayout(grid, 1)

        self._mode_changed()
        self.reload_layers()
        QgsProject.instance().layersAdded.connect(lambda *_: self.reload_layers())
        QgsProject.instance().layersRemoved.connect(lambda *_: self.reload_layers())

    # ------------------------------------------------------------------ couches
    def reload_layers(self):
        current = self.layer_combo.currentData()
        self.layer_combo.blockSignals(True)
        self.layer_combo.clear()
        self._layers = vector_layers()
        for lyr in self._layers:
            self.layer_combo.addItem(lyr.name(), lyr.id())
        j = self.layer_combo.findData(current)
        self.layer_combo.setCurrentIndex(max(0, j))
        self.layer_combo.blockSignals(False)

        zcur = self.zones_combo.currentData()
        self.zones_combo.clear()
        self.zones_combo.addItem(tr("pub.no_zones"), None)
        for lyr in self._layers:
            if lyr.geometryType() == Qgis.GeometryType.Polygon:
                self.zones_combo.addItem(lyr.name(), lyr.id())
        self.zones_combo.setCurrentIndex(max(0, self.zones_combo.findData(zcur)))

        ccur = self.conn_combo.currentText()
        self.conn_combo.clear()
        conns = PU.postgres_connections()
        self.conn_combo.addItems(conns)
        if ccur in conns:
            self.conn_combo.setCurrentText(ccur)
        self.pg_btn.setEnabled(bool(conns))
        if not conns:
            self.conn_combo.addItem(tr("pub.no_connection"))
        self.pm_btn.setEnabled(PU.pmtiles_available())
        self.pm_btn.setToolTip("" if PU.pmtiles_available() else tr("pub.pmtiles_missing"))

        if not self._layers:
            self.banner.show_message(tr("pub.no_layer"), "info")
        else:
            self.banner.hide()
        self._layer_changed()

    def _source(self):
        lid = self.layer_combo.currentData()
        lyr = QgsProject.instance().mapLayer(lid) if lid else None
        if lyr is None:
            self.banner.show_message(tr("pub.no_layer"), "error")
        return lyr

    def _layer_changed(self, *_):
        lid = self.layer_combo.currentData()
        lyr = QgsProject.instance().mapLayer(lid) if lid else None
        self.fields.clear()
        self.time_combo.clear()
        self.time_combo.addItem(tr("pub.no_time"), "")
        self._infos = []
        if lyr is None:
            return
        self._infos = PU.field_infos(lyr, layer_meta(lyr))
        for info in self._infos:
            text = info.name + (f"  ·  {tr('pub.reason.' + info.reason)}" if info.reason else "")
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, info.name)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked if info.reason else Qt.CheckState.Checked)
            self.fields.addItem(it)
            if info.is_date:
                self.time_combo.addItem(info.name, info.name)
        pref = "submitted_at" if self.time_combo.findData("submitted_at") >= 0 else ""
        self.time_combo.setCurrentIndex(max(0, self.time_combo.findData(pref)) if pref else min(1, self.time_combo.count() - 1))
        has_dates = self.time_combo.count() > 1
        self.time_btn.setEnabled(has_dates)
        self.time_btn.setToolTip("" if has_dates else tr("pub.no_date_field", layer=lyr.name()))
        if not self.title_edit.text() or self.title_edit.property("auto"):
            self.title_edit.setText(lyr.name())
            self.title_edit.setProperty("auto", True)
        self.table_edit.setText(safe_name(lyr.name()) + "_public")
        self._fill_days(lyr)

    def _check_fields(self, state):
        """True : tout cocher ; None : revenir à la suggestion."""
        for i in range(self.fields.count()):
            it = self.fields.item(i)
            info = self._infos[i]
            on = True if state else not info.reason
            it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def _mode_changed(self, *_):
        mode = self.mode_combo.currentData()
        self.distance.setEnabled(mode != P.MODE_EXACT)
        self.min_count.setEnabled(mode == P.MODE_AGGREGATE)
        self.mode_note.setText(tr(f"pub.note.{mode}"))

    def _time_changed(self, *_):
        lid = self.layer_combo.currentData()
        lyr = QgsProject.instance().mapLayer(lid) if lid else None
        if lyr is not None:
            self._fill_days(lyr)

    def _fill_days(self, lyr):
        self.days.setRowCount(0)
        field = self.time_combo.currentData()
        if not field or lyr.fields().indexFromName(field) < 0:
            return
        rows = W.daily_counts(PU.iso_day(f[field]) for f in lyr.getFeatures())
        for day, n, total in rows:
            r = self.days.rowCount()
            self.days.insertRow(r)
            self.days.setItem(r, 0, item(day))
            self.days.setItem(r, 1, item(n, align_right=True))
            self.days.setItem(r, 2, item(total, align_right=True))

    # ------------------------------------------------------------------ réglages
    def settings(self) -> P.PrivacySettings:
        excluded = set()
        for i in range(self.fields.count()):
            it = self.fields.item(i)
            if it.checkState() != Qt.CheckState.Checked:
                excluded.add(it.data(Qt.ItemDataRole.UserRole))
        s = P.PrivacySettings(excluded, self.mode_combo.currentData(), self.distance.value(), self.min_count.value())
        self.ctx.set_setting("pub_mode", s.mode)
        self.ctx.set_setting("pub_distance_m", int(s.distance_m))
        self.ctx.set_setting("pub_min_count", s.min_count)
        return s

    def privacy_summary(self, s: P.PrivacySettings) -> str:
        return tr(f"pub.privacy_summary.{s.mode}", d=int(s.distance_m), k=s.min_count)

    def _public(self, lyr, s):
        return PU.public_layer(lyr, s, tr("pub.preview_layer", layer=lyr.name()))

    def _run(self, what, fn):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return fn()
        except Exception as exc:
            log("error", f"publication ({what}) : {exc}")
            self.banner.show_message(error_text(exc), "error")
            return None
        finally:
            QApplication.restoreOverrideCursor()

    def _history(self, lyr, message, n):
        self.ctx.add_history("publish", layer=lyr.name(), ok=True, counts={"features": n}, message=message)

    def _ask_path(self, name, ext, filt):
        default = os.path.join(self.ctx.default_output_dir(), f"{name}.{ext}")
        path, _ = QFileDialog.getSaveFileName(self, "KoboConnector", default, filt)
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return path

    # ------------------------------------------------------------------ actions
    def add_preview(self):
        lyr = self._source()
        if lyr is None:
            return
        s = self.settings()
        res = self._run("aperçu", lambda: self._public(lyr, s))
        if res is None:
            return
        project = QgsProject.instance()
        project.addMapLayer(res.layer, False)
        project.layerTreeRoot().insertLayer(0, res.layer)
        self.banner.show_message(tr("pub.preview_done", kept=res.kept, dropped=res.dropped), "success")
        return res.layer

    def build_page(self, lyr, s):
        res = self._public(lyr, s)
        time_field = self.time_combo.currentData() or ""
        main = PU.webmap_layer(lyr, res, s, lyr.name(), time_field, tr("pub.count"))
        layers = [main]
        zones = QgsProject.instance().mapLayer(self.zones_combo.currentData()) if self.zones_combo.currentData() else None
        if zones is not None:
            layers.insert(0, PU.zones_webmap_layer(zones, zones.name()))
        texts = {k: tr(f"pub.web.{k}") for k in WEB_TEXTS}
        title = self.title_edit.text().strip() or lyr.name()
        page = W.build_html(title, layers, note=self.privacy_summary(s), basemap=self.basemap.isChecked(),
                            texts=texts, generated=dt.date.today().strftime("%d/%m/%Y"), lang=language())
        return page, len(main["features"])

    def export_html(self, path=None):
        lyr = self._source()
        if lyr is None:
            return
        path = path or self._ask_path(safe_name(self.title_edit.text() or lyr.name()), "html", "HTML (*.html)")
        if not path:
            return
        s = self.settings()
        out = self._run("carte web", lambda: self.build_page(lyr, s))
        if out is None:
            return
        page, n = out
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        self.last_html = path
        self.open_btn.setEnabled(True)
        self.banner.show_message(tr("pub.html_done", path=path, n=n), "success")
        self._history(lyr, "html", n)
        return path

    def open_map(self):
        if self.last_html and os.path.exists(self.last_html):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_html))

    def enable_time(self):
        lyr = self._source()
        if lyr is None:
            return
        field = self.time_combo.currentData()
        if not field:
            key = "pub.choose_time" if self.time_combo.count() > 1 else "pub.no_date_field"
            self.banner.show_message(tr(key, layer=lyr.name()), "warning")
            return
        if PU.enable_temporal(lyr, field):
            self._fill_days(lyr)
            self.banner.show_message(tr("pub.time_done", layer=lyr.name()), "success")
            self._open_temporal_controller()

    def disable_time(self):
        lyr = self._source()
        if lyr is None:
            return
        PU.disable_temporal(lyr)
        self.banner.show_message(tr("pub.time_removed", layer=lyr.name()), "info")

    def _open_temporal_controller(self):
        iface = getattr(self.ctx, "iface", None)
        if iface is None:
            return
        try:
            from qgis.PyQt.QtWidgets import QDockWidget
            for dock in iface.mainWindow().findChildren(QDockWidget):
                if "temporal" in dock.objectName().lower():
                    dock.show()
                    dock.raise_()
                    break
        except Exception as exc:       # confort seulement : le message indique déjà le chemin
            log("warning", f"contrôleur temporel : {exc}")

    def send_postgis(self, confirm=None):
        lyr = self._source()
        if lyr is None:
            return
        conn = self.conn_combo.currentText()
        schema = self.schema_edit.text().strip() or "public"
        table = safe_name(self.table_edit.text())
        self.table_edit.setText(table)
        s = self.settings()
        res = self._run("PostGIS", lambda: self._public(lyr, s))
        if res is None:
            return

        def write(overwrite):
            return PU.export_postgis(res.layer, conn, schema, table, overwrite)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            try:
                n = write(False)
            except PU.TableExists:
                QApplication.restoreOverrideCursor()
                ok = confirm(table) if confirm else QMessageBox.question(
                    self, "KoboConnector", tr("pub.table_exists", table=f"{schema}.{table}"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                if not ok:
                    return
                n = write(True)
        except Exception as exc:
            log("error", f"publication (PostGIS) : {exc}")
            self.banner.show_message(error_text(exc), "error")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.banner.show_message(tr("pub.postgis_done", n=n, table=f"{schema}.{table}"), "success")
        self._history(lyr, "postgis", n)
        return n

    def export_pmtiles(self, path=None):
        lyr = self._source()
        if lyr is None:
            return
        if not PU.pmtiles_available():
            self.banner.show_message(tr("pub.pmtiles_missing"), "error")
            return
        path = path or self._ask_path(safe_name(lyr.name()), "pmtiles", "PMTiles (*.pmtiles)")
        if not path:
            return
        s = self.settings()
        zmin, zmax = sorted((self.zmin.value(), self.zmax.value()))
        res = self._run("PMTiles", lambda: self._public(lyr, s))
        if res is None:
            return
        done = self._run("PMTiles", lambda: PU.export_pmtiles(res.layer, path, safe_name(lyr.name()), zmin, zmax))
        if done:
            self.banner.show_message(tr("pub.pmtiles_done", path=path), "success")
            self._history(lyr, "pmtiles", res.kept)
        return done
