"""Page Suivi de collecte : styles de la couche importée, contrôle qualité, couverture par zone."""

from qgis.core import Qgis, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import (QApplication, QComboBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
                                 QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from ..core import quality as Q
from ..gis import monitoring as MO
from ..utils.i18n import error_text, tr
from ..utils.logger import log
from .sync_page import synced_project_layers
from .widgets import Banner, Card, button, hint, item, label, make_table, section

STYLES = [(MO.STYLE_AGENT, "mon.style_agent"), (MO.STYLE_VALIDATION, "mon.style_validation"),
          (MO.STYLE_DATE, "mon.style_date")]


def issue_labels():
    return {c: tr(f"mon.issue.{c}") for c in Q.ISSUES}


def polygon_layers():
    return [lyr for lyr in QgsProject.instance().mapLayers().values()
            if isinstance(lyr, QgsVectorLayer) and lyr.isValid()
            and lyr.geometryType() == Qgis.GeometryType.Polygon]


def _spin(maximum: int, value: int, suffix: str) -> QSpinBox:
    s = QSpinBox()
    s.setRange(0, maximum)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setSpecialValueText(tr("mon.off"))     # 0 = contrôle désactivé
    return s


class MonitorPage(QWidget):
    def sizeHint(self):
        # Les zones défilantes gardent la fenêtre à la hauteur des autres pages.
        hint = super().sizeHint()
        return QSize(hint.width(), min(hint.height(), 560))

    def hasHeightForWidth(self):
        # Les textes à la ligne de la colonne de droite ne doivent pas étirer la fenêtre.
        return False

    def heightForWidth(self, width):
        return -1

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._layers = []
        root = QVBoxLayout(self)
        root.addWidget(hint(tr("mon.intro")))
        row = QHBoxLayout()
        row.addWidget(label(tr("sync.layer")))
        self.layer_combo = QComboBox()
        row.addWidget(self.layer_combo, 1)
        row.addWidget(button(tr("btn.refresh"), "", self.reload_layers, "refresh"))
        root.addLayout(row)
        self.banner = Banner()
        root.addWidget(self.banner)

        grid = QGridLayout()
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 3)
        grid.setHorizontalSpacing(18)
        left = QVBoxLayout()

        left.addWidget(section(tr("mon.style")))
        srow = QHBoxLayout()
        self.style_combo = QComboBox()
        for key, tkey in STYLES:
            self.style_combo.addItem(tr(tkey), key)
        srow.addWidget(self.style_combo, 1)
        srow.addWidget(button(tr("mon.apply_style"), "secondary", self.apply_style))
        left.addLayout(srow)

        left.addWidget(section(tr("mon.qc")))
        form = QFormLayout()
        self.max_acc = _spin(1000, ctx.setting("qc_max_accuracy_m"), " m")
        self.min_dur = _spin(600, ctx.setting("qc_min_duration_min"), " min")
        self.max_dur = _spin(1440, ctx.setting("qc_max_duration_min"), " min")
        self.dup_dist = _spin(1000, ctx.setting("qc_duplicate_m"), " m")
        self.area_combo = QComboBox()
        form.addRow(tr("mon.max_acc"), self.max_acc)
        form.addRow(tr("mon.min_dur"), self.min_dur)
        form.addRow(tr("mon.max_dur"), self.max_dur)
        form.addRow(tr("mon.dup_dist"), self.dup_dist)
        form.addRow(tr("mon.area"), self.area_combo)
        left.addLayout(form)
        left.addWidget(hint(tr("mon.qc_note")))
        qrow = QHBoxLayout()
        qrow.addStretch(1)
        qrow.addWidget(button(tr("mon.run_qc"), "primary", self.run_qc))
        left.addLayout(qrow)

        left.addWidget(section(tr("mon.coverage")))
        cform = QFormLayout()
        self.zone_combo = QComboBox()
        self.zone_combo.currentIndexChanged.connect(self._fill_target_fields)
        self.target_combo = QComboBox()
        cform.addRow(tr("mon.zones"), self.zone_combo)
        cform.addRow(tr("mon.target"), self.target_combo)
        left.addLayout(cform)
        left.addWidget(hint(tr("mon.coverage_note")))
        crow = QHBoxLayout()
        crow.addStretch(1)
        crow.addWidget(button(tr("mon.run_coverage"), "secondary", self.run_coverage))
        left.addLayout(crow)
        left.addStretch(1)

        right = QVBoxLayout()
        cards = QGridLayout()
        self.c_total = Card(tr("mon.card_total"), "–", "table", "#1F6FB2")
        self.c_flagged = Card(tr("mon.card_flagged"), "–", "warning", "#B7791F")
        self.c_gps = Card(tr("mon.card_gps"), "–", "globe", "#C0392B")
        self.c_dup = Card(tr("mon.card_dup"), "–", "layer", "#1F6FB2")
        for i, c in enumerate((self.c_total, self.c_flagged, self.c_gps, self.c_dup)):
            cards.addWidget(c, i // 2, i % 2)
        right.addLayout(cards)
        right.addWidget(section(tr("mon.by_agent")))
        self.agents = make_table([tr("mon.col.agent"), tr("mon.col.subs"), tr("mon.col.flagged"),
                                  tr("mon.col.duration")], sortable=True)
        self.agents.setColumnWidth(0, 200)
        self.agents.setColumnWidth(1, 110)
        self.agents.setColumnWidth(2, 110)
        right.addWidget(self.agents, 3)
        right.addWidget(section(tr("mon.by_issue")))
        self.issues = make_table([tr("exp.col.problem"), "#"])
        self.issues.setColumnWidth(0, 320)
        right.addWidget(self.issues, 2)
        for t in (self.agents, self.issues):     # la page ne doit pas agrandir la fenêtre
            t.setMinimumHeight(80)

        lw, rw = QWidget(), QWidget()
        lw.setLayout(left)
        rw.setLayout(right)
        left.setContentsMargins(0, 0, 0, 0)
        right.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()                 # réglages défilants : la fenêtre garde sa taille
        scroll.setWidget(lw)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        lw.setAutoFillBackground(False)
        lw.setObjectName("MonitorSettings")
        lw.setStyleSheet("#MonitorSettings { background: transparent; }")
        grid.addWidget(scroll, 0, 0)
        rw.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        grid.addWidget(rw, 0, 1)
        root.addLayout(grid, 1)

        self.reload_layers()
        QgsProject.instance().layersAdded.connect(lambda *_: self.reload_layers())
        QgsProject.instance().layersRemoved.connect(lambda *_: self.reload_layers())

    # ------------------------------------------------------------------
    def reload_layers(self):
        self.layer_combo.clear()
        self._layers = synced_project_layers()
        for i, (lyr, path, name, meta) in enumerate(self._layers):
            self.layer_combo.addItem(f"{lyr.name()} ({meta.get('form_name', '')})", i)
        self._polys = polygon_layers()
        for combo, none_key in ((self.area_combo, "mon.none_area"), (self.zone_combo, "mon.choose_zones")):
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(tr(none_key), None)
            for lyr in self._polys:
                combo.addItem(lyr.name(), lyr.id())
            j = combo.findData(current)
            combo.setCurrentIndex(max(0, j))
            combo.blockSignals(False)
        self._fill_target_fields()
        if not self._layers:
            self.banner.show_message(tr("sync.no_layer"), "info")
        else:
            self.banner.hide()

    def _fill_target_fields(self, *_):
        current = self.target_combo.currentData()
        self.target_combo.clear()
        self.target_combo.addItem(tr("mon.no_target"), "")
        lyr = self._layer_by_id(self.zone_combo.currentData())
        if lyr is not None:
            for f in lyr.fields():
                if f.isNumeric():
                    self.target_combo.addItem(f.name(), f.name())
        j = self.target_combo.findData(current)
        self.target_combo.setCurrentIndex(max(0, j))

    @staticmethod
    def _layer_by_id(layer_id):
        return QgsProject.instance().mapLayer(layer_id) if layer_id else None

    def _current(self):
        i = self.layer_combo.currentData()
        if i is None or i >= len(self._layers):
            self.banner.show_message(tr("sync.no_layer"), "error")
            return None
        return self._layers[i]

    def _add_layer(self, lyr, near, above=True):
        """Ajoute une couche de résultat juste au-dessus (ou au-dessous) de la couche importée."""
        project = QgsProject.instance()
        project.addMapLayer(lyr, False)
        root = project.layerTreeRoot()
        node = root.findLayer(near.id())
        parent = node.parent() if node is not None else root
        idx = parent.children().index(node) + (0 if above else 1) if node is not None else 0
        parent.insertLayer(idx, lyr)

    # ------------------------------------------------------------------
    def apply_style(self):
        cur = self._current()
        if not cur:
            return
        lyr = cur[0]
        n = MO.style_layer(lyr, self.style_combo.currentData(), tr("mon.empty"))
        if n:
            self.banner.show_message(tr("mon.styled", n=n, layer=lyr.name()), "success")
        else:
            self.banner.show_message(tr("mon.style_no_field"), "warning")

    def run_qc(self):
        cur = self._current()
        if not cur:
            return
        lyr, path, name, meta = cur
        settings = Q.QcSettings(self.max_acc.value(), self.min_dur.value(), self.max_dur.value(),
                                self.dup_dist.value())
        for key, w in (("qc_max_accuracy_m", self.max_acc), ("qc_min_duration_min", self.min_dur),
                       ("qc_max_duration_min", self.max_dur), ("qc_duplicate_m", self.dup_dist)):
            self.ctx.set_setting(key, w.value())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            records = MO.records_from_layer(lyr, meta)
            area = self._layer_by_id(self.area_combo.currentData())
            outside = MO.outside_ids(records, area) if area is not None else None
            report = Q.check(records, settings, outside)
            labels = issue_labels()
            qc = MO.qc_layer(records, report, tr("mon.qc_layer", layer=lyr.name()), labels)
        except Exception as exc:
            log("error", f"contrôle qualité {name}: {exc}")
            self.banner.show_message(error_text(exc), "error")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._show_report(report, labels)
        if qc.featureCount():
            self._add_layer(qc, lyr)
        self.banner.show_message(tr("mon.qc_done", total=report.total, flagged=report.flagged,
                                    shown=qc.featureCount()), "success" if not report.flagged else "info")
        self.ctx.add_history("validate", form=meta.get("form_name", ""), layer=name, ok=True,
                             counts={"checked": report.total, "flagged": report.flagged}, message="qc")

    def _show_report(self, report, labels):
        self.c_total.set_value(report.total)
        self.c_flagged.set_value(report.flagged)
        self.c_gps.set_value(report.count(Q.GPS_ACCURACY) + report.count(Q.GPS_MISSING))
        self.c_dup.set_value(report.count(Q.DUPLICATE))
        self.agents.setSortingEnabled(False)
        self.agents.setRowCount(0)
        for a in report.agents:
            r = self.agents.rowCount()
            self.agents.insertRow(r)
            self.agents.setItem(r, 0, item(a.agent or tr("mon.empty")))
            self.agents.setItem(r, 1, item(a.total, align_right=True))
            self.agents.setItem(r, 2, item(a.flagged, align_right=True, color="#B7791F" if a.flagged else None))
            self.agents.setItem(r, 3, item(a.median_duration_min if a.median_duration_min is not None else "",
                                           align_right=True))
        self.agents.setSortingEnabled(True)
        self.issues.setRowCount(0)
        for code in Q.ISSUES:
            n = report.count(code)
            if n:
                r = self.issues.rowCount()
                self.issues.insertRow(r)
                self.issues.setItem(r, 0, item(labels[code]))
                self.issues.setItem(r, 1, item(n, align_right=True))

    def run_coverage(self):
        cur = self._current()
        if not cur:
            return
        lyr = cur[0]
        zones = self._layer_by_id(self.zone_combo.currentData())
        if zones is None:
            self.banner.show_message(tr("mon.choose_zones_first"), "warning")
            return
        target = self.target_combo.currentData() or ""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            cov = MO.coverage_layer(lyr, zones, tr("mon.coverage_layer", layer=lyr.name()), target,
                                    {"over": tr("mon.over_target")})
        except Exception as exc:
            log("error", f"couverture {lyr.name()}: {exc}")
            self.banner.show_message(error_text(exc), "error")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._add_layer(cov, lyr, above=False)   # les zones sous les points
        counted = sum(f["kc_soumissions"] or 0 for f in cov.getFeatures())
        self.banner.show_message(tr("mon.coverage_done", zones=cov.featureCount(), n=counted), "success")
