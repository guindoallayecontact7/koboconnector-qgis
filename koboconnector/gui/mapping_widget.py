"""Tableau de correspondance : Question Kobo | Type | Champ QGIS | Correspondance | Statut."""

import os

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QVBoxLayout,
                                 QWidget)

from ..core import mapping_engine as M
from ..core.mapping_engine import Mapping
from ..utils.i18n import tr
from .widgets import Banner, button, hint, item, label, make_table

STATUS_COLOR = {M.OK: "#167A52", M.TO_CONFIRM: "#1F6FB2", M.TYPE_WARNING: "#B7791F", M.INCOMPATIBLE: "#C0392B",
                M.AMBIGUOUS: "#B7791F", M.UNMAPPED: "#5F6B7A", M.REQUIRED_MISSING: "#C0392B"}
NONE, GEOM, CENTROID, CONST = "__none__", "__geometry__", "__centroid__", "__constant__"


class MappingWidget(QWidget):
    changed = pyqtSignal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.mapping: Mapping = None
        self.layer_name = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(hint(tr("map.intro")))
        bar = QHBoxLayout()
        bar.addWidget(button(tr("map.auto"), "", self.auto))
        bar.addWidget(button(tr("map.confirm_all"), "", self.confirm_all))
        bar.addWidget(button(tr("map.clear"), "", self.clear_all))
        bar.addStretch(1)
        self.only_req = QCheckBox(tr("map.only_required"))
        self.only_req.toggled.connect(self.refresh)
        bar.addWidget(self.only_req)
        bar.addWidget(button(tr("map.load_tpl"), "", self.load_template))
        bar.addWidget(button(tr("map.save_tpl"), "", self.save_template))
        root.addLayout(bar)
        self.table = make_table([tr("map.col.question"), tr("map.col.type"), tr("map.col.source"),
                                 tr("map.col.match"), tr("map.col.status")])
        self.table.setColumnWidth(0, 300)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 260)
        self.table.setColumnWidth(3, 150)
        root.addWidget(self.table, 1)
        self.summary = label("", "Hint")
        root.addWidget(self.summary)
        self.banner = Banner()
        root.addWidget(self.banner)

    # ------------------------------------------------------------------
    def set_mapping(self, mapping: Mapping, layer_name: str = ""):
        self.mapping = mapping
        self.layer_name = layer_name
        self.banner.clear_message()
        n_rep = len(mapping.form.repeat_questions())
        if n_rep:
            self.banner.show_message(tr("map.repeat_note", n=n_rep), "info")
        self.refresh()

    def auto(self):
        if self.mapping:
            for xp in list(self.mapping.entries):
                self.mapping.clear(xp)
            self.mapping.auto_map()
            self.refresh()

    def confirm_all(self):
        if self.mapping:
            for xp, e in self.mapping.entries.items():
                if e.status == M.TO_CONFIRM:
                    self.mapping.confirm(xp)
            self.refresh()

    def clear_all(self):
        if self.mapping:
            for xp in list(self.mapping.entries):
                self.mapping.clear(xp)
            self.refresh()

    def refresh(self, *_):
        self.table.setRowCount(0)
        if not self.mapping:
            self.summary.setText(tr("map.standalone_hint"))
            return
        m = self.mapping
        m.refresh_required()
        qmap = m.form.by_xpath()
        for xpath, e in m.entries.items():
            q = qmap[xpath]
            if self.only_req.isChecked() and not q.required:
                continue
            r = self.table.rowCount()
            self.table.insertRow(r)
            star = " *" if q.required else ""
            qi = item(f"{q.label}{star}  ({q.name})", xpath)
            qi.setToolTip(f"{q.xpath}\n{q.hint}" if q.hint else q.xpath)
            self.table.setItem(r, 0, qi)
            self.table.setItem(r, 1, item(q.type))
            self.table.setCellWidget(r, 2, self._combo(xpath, e, q))
            match = f"{int(round(e.score * 100))} %" if e.source == M.SRC_FIELD and e.score else ""
            if e.status == M.AMBIGUOUS and e.candidates:
                match = " / ".join(e.candidates[:3])
            self.table.setItem(r, 3, item(match))
            st = item(tr(f"mstatus.{e.status}"), color=STATUS_COLOR.get(e.status))
            if e.note:
                st.setToolTip(e.note)
            self.table.setItem(r, 4, st)
        self._summary()

    def _combo(self, xpath, e, q):
        cb = QComboBox()
        cb.addItem(tr("map.none"), NONE)
        if q.family in ("geopoint", "geotrace", "geoshape"):
            if self.mapping.geom_kind != "none":
                if M.geometry_compatibility(self.mapping.geom_kind, q) == M.SRC_GEOMETRY:
                    cb.addItem(tr("map.geometry"), GEOM)
                if q.type == "geopoint" and self.mapping.geom_kind in ("line", "polygon"):
                    cb.addItem(tr("map.centroid"), CENTROID)
        for f in self.mapping.fields:
            comp = M.type_compatibility(f.family, q)
            if comp == M.INCOMPATIBLE and not (e.source == M.SRC_FIELD and e.value == f.name):
                continue
            text = f.name + (f" ({f.alias})" if f.alias else "") + f"  [{f.family}]"
            cb.addItem(text, f.name)
        cb.addItem(tr("map.constant") if e.source != M.SRC_CONSTANT else f"✎ « {e.value} »", CONST)
        # sélection courante
        if e.source == M.SRC_FIELD:
            idx = cb.findData(e.value)
        elif e.source == M.SRC_GEOMETRY:
            idx = cb.findData(GEOM)
        elif e.source == M.SRC_CENTROID:
            idx = cb.findData(CENTROID)
        elif e.source == M.SRC_CONSTANT:
            idx = cb.findData(CONST)
        else:
            idx = 0
        cb.setCurrentIndex(max(0, idx))
        cb.currentIndexChanged.connect(lambda _i, x=xpath, c=cb: self._on_choice(x, c))
        return cb

    def _on_choice(self, xpath, cb):
        data = cb.currentData()
        m = self.mapping
        if data == NONE:
            m.clear(xpath)
        elif data == GEOM:
            m.set_geometry(xpath, M.SRC_GEOMETRY)
        elif data == CENTROID:
            m.set_geometry(xpath, M.SRC_CENTROID)
        elif data == CONST:
            q = m.form.by_xpath()[xpath]
            current = m.entries[xpath].value if m.entries[xpath].source == M.SRC_CONSTANT else ""
            hint_txt = ""
            if q.choices:
                hint_txt = "\n(" + ", ".join(c.name for c in q.choices[:20]) + ")"
            text, ok = QInputDialog.getText(self, "KoboConnector", tr("map.constant_prompt", q=q.label) + hint_txt,
                                            text=current)
            if ok and text.strip():
                m.set_constant(xpath, text.strip())
        else:
            m.set_field(xpath, data)
        # rafraîchir après le traitement du signal en cours
        from qgis.PyQt.QtCore import QTimer
        QTimer.singleShot(0, self.refresh)
        self.changed.emit()

    def _summary(self):
        counts = {}
        for e in self.mapping.entries.values():
            counts[e.status] = counts.get(e.status, 0) + 1
        problems = counts.get(M.INCOMPATIBLE, 0) + counts.get(M.AMBIGUOUS, 0) + counts.get(M.TYPE_WARNING, 0)
        self.summary.setText(tr("map.summary", ok=counts.get(M.OK, 0), confirm=counts.get(M.TO_CONFIRM, 0),
                                problems=problems, req=counts.get(M.REQUIRED_MISSING, 0)))
        self.changed.emit()

    def is_blocking(self) -> bool:
        return bool(self.mapping is None or self.mapping.blocking())

    # ------------------------------------------------------------------ modèles
    def save_template(self):
        if not self.mapping:
            return
        default = os.path.join(self.ctx.template_dir, f"{self.mapping.form.id_string}.json")
        path, _ = QFileDialog.getSaveFileName(self, tr("map.save_tpl"), default, "JSON (*.json)")
        if path:
            M.save_template(path, self.mapping, self.layer_name)
            self.banner.show_message(tr("map.tpl_saved", path=path), "success")

    def load_template(self):
        if not self.mapping:
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("map.load_tpl"), self.ctx.template_dir, "JSON (*.json)")
        if not path:
            return
        try:
            data = M.load_template(path)
        except Exception as exc:
            self.banner.show_message(str(exc), "error")
            return
        for xp in list(self.mapping.entries):
            self.mapping.clear(xp)
        skipped = self.mapping.apply_template(data)
        self.refresh()
        self.banner.show_message(tr("map.tpl_skipped", items=", ".join(skipped) or "—"), "info")
