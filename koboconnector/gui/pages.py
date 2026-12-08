"""Pages simples : tableau de bord, correspondance (modèles), rapports, paramètres, à propos."""

import json
import os

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
                                 QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                                 QSpinBox, QTextBrowser, QVBoxLayout, QWidget)

from ..core import history as H
from ..utils.i18n import tr
from ..utils.logger import log
from .widgets import Banner, Card, button, hint, item, label, make_table, section, short_date

PLUGIN_DIR = os.path.dirname(os.path.dirname(__file__))


def kind_label(kind):
    return tr(f"rep.kind.{kind}") if kind else ""


def counts_text(c: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in (c or {}).items() if v not in (0, None, ""))


# ======================================================================== tableau de bord
class DashboardPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.c_conn = Card(tr("dash.connection"), tr("app.not_connected"), "link")
        self.c_forms = Card(tr("dash.forms"), "–", "form", "#1F6FB2")
        self.c_subs = Card(tr("dash.submissions"), "–", "database", "#1F6FB2")
        self.c_sent = Card(tr("dash.sent"), "0", "upload")
        self.c_errors = Card(tr("dash.errors"), "0", "error", "#C0392B")
        self.c_sync = Card(tr("dash.last_sync"), tr("common.never"), "sync")
        for i, c in enumerate((self.c_conn, self.c_forms, self.c_subs, self.c_sent, self.c_errors, self.c_sync)):
            grid.addWidget(c, i // 3, i % 3)
        root.addLayout(grid)
        self.c_imported = label("", "Hint")
        root.addWidget(self.c_imported)
        qa = QHBoxLayout()
        qa.addWidget(section(tr("dash.quick")))
        qa.addStretch(1)
        for key, page, kind in (("conn.connect", "connection", ""), ("nav.import", "import", "secondary"),
                                ("nav.export", "export", "primary"), ("nav.sync", "sync", "")):
            qa.addWidget(button(tr(key), kind, lambda _=False, p=page: ctx.open_page.emit(p, None)))
        root.addLayout(qa)
        root.addWidget(section(tr("dash.activity")))
        self.activity = make_table([tr("rep.col.time"), tr("rep.col.kind"), tr("rep.col.form"),
                                    tr("rep.col.result"), tr("rep.col.details")])
        self.activity.setColumnWidth(0, 165)
        self.activity.setColumnWidth(2, 260)
        root.addWidget(self.activity, 1)
        ctx.connection_changed.connect(self.refresh)
        ctx.forms_changed.connect(self.refresh)
        ctx.history_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        ctx = self.ctx
        if ctx.connected:
            self.c_conn.set_value(ctx.username, ctx.account.server_url)
            self.c_forms.set_value(len(ctx.forms))
            self.c_subs.set_value(sum(f.submission_count for f in ctx.forms))
        else:
            self.c_conn.set_value(tr("app.not_connected"))
            self.c_forms.set_value("–")
            self.c_subs.set_value("–")
        t = ctx.history.totals()
        self.c_sent.set_value(t["sent"])
        self.c_errors.set_value(t["errors"])
        self.c_sync.set_value(short_date(t["last_sync"]) or tr("common.never"))
        self.c_imported.setText(f"{tr('dash.imported')} : {t['imported']}")
        entries = ctx.history.entries(15)
        self.activity.setRowCount(0)
        if not entries:
            self.activity.insertRow(0)
            self.activity.setItem(0, 0, item(tr("dash.no_activity")))
            self.activity.setSpan(0, 0, 1, 5)
            return
        for e in entries:
            r = self.activity.rowCount()
            self.activity.insertRow(r)
            self.activity.setItem(r, 0, item(short_date(e.get("time"))))
            self.activity.setItem(r, 1, item(kind_label(e.get("kind"))))
            self.activity.setItem(r, 2, item(e.get("form") or e.get("message", "")))
            res = tr("rep.dry") if e.get("dry_run") else (tr("rep.ok") if e.get("ok") else tr("rep.fail"))
            self.activity.setItem(r, 3, item(res, color="#167A52" if e.get("ok") else "#C0392B"))
            self.activity.setItem(r, 4, item(counts_text(e.get("counts"))))


# ======================================================================== correspondance
class MappingPage(QWidget):
    """Gestion des modèles de correspondance enregistrés."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        root.addWidget(hint(tr("map.intro")))
        root.addWidget(hint(tr("map.standalone_hint")))
        row = QHBoxLayout()
        row.addWidget(button(tr("nav.export"), "primary", lambda: ctx.open_page.emit("export", None)))
        row.addStretch(1)
        row.addWidget(button(tr("btn.refresh"), "", self.refresh))
        row.addWidget(button(tr("btn.open_folder"), "", lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(ctx.template_dir))))
        root.addLayout(row)
        root.addWidget(section(tr("map.load_tpl").rstrip("…")))
        self.table = make_table([tr("rep.col.form"), tr("rep.col.layer"), "#", tr("rep.col.details")])
        self.table.setColumnWidth(0, 260)
        self.table.setColumnWidth(1, 200)
        root.addWidget(self.table, 1)
        drow = QHBoxLayout()
        drow.addStretch(1)
        drow.addWidget(button(tr("btn.delete"), "danger", self.delete))
        root.addLayout(drow)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        d = self.ctx.template_dir
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not name.endswith(".json"):
                continue
            path = os.path.join(d, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError) as exc:  # journal illisible : non affiché
                log("warning", f"{name} : {exc}")
                continue
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, item(data.get("form_name") or data.get("form_uid"), path))
            self.table.setItem(r, 1, item(data.get("layer", "")))
            self.table.setItem(r, 2, item(len(data.get("entries", [])), align_right=True))
            self.table.setItem(r, 3, item(name))

    def delete(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        path = self.table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "KoboConnector", f"{tr('btn.delete')} : {os.path.basename(path)} ?") == QMessageBox.StandardButton.Yes:
            os.remove(path)
            self.refresh()


# ======================================================================== rapports
class ReportsPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        self.totals = label("", wrap=True)
        root.addWidget(self.totals)
        row = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItem(tr("forms.filter_all"), "")
        for k in (H.EXPORT, H.IMPORT, H.SYNC, H.CONNECT):
            self.kind.addItem(kind_label(k), k)
        self.kind.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.kind)
        row.addStretch(1)
        row.addWidget(button(tr("rep.export_csv"), "", self.export_csv))
        row.addWidget(button(tr("rep.export_xlsx"), "secondary", self.export_xlsx))
        row.addWidget(button(tr("rep.clear"), "danger", self.clear))
        root.addLayout(row)
        self.banner = Banner()
        root.addWidget(self.banner)
        self.table = make_table([tr("rep.col.time"), tr("rep.col.kind"), tr("rep.col.form"), tr("rep.col.layer"),
                                 tr("rep.col.result"), tr("rep.col.duration"), tr("rep.col.details")], sortable=True)
        self.table.setColumnWidth(0, 165)
        self.table.setColumnWidth(2, 220)
        self.table.setColumnWidth(3, 150)
        root.addWidget(self.table, 1)
        ctx.history_changed.connect(self.refresh)
        self.refresh()

    def _entries(self):
        k = self.kind.currentData()
        return [e for e in self.ctx.history.entries() if not k or e.get("kind") == k]

    def refresh(self, *_):
        t = self.ctx.history.totals()
        self.totals.setText(tr("rep.totals", ops=t["operations"], sent=t["sent"], imp=t["imported"], err=t["errors"]))
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for e in self._entries():
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, item(short_date(e.get("time"))))
            self.table.setItem(r, 1, item(kind_label(e.get("kind"))))
            self.table.setItem(r, 2, item(e.get("form")))
            self.table.setItem(r, 3, item(e.get("layer")))
            res = tr("rep.dry") if e.get("dry_run") else (tr("rep.ok") if e.get("ok") else tr("rep.fail"))
            self.table.setItem(r, 4, item(res, color="#167A52" if e.get("ok") else "#C0392B"))
            self.table.setItem(r, 5, item(e.get("duration_s"), align_right=True))
            det = counts_text(e.get("counts"))
            if e.get("message"):
                det = f"{det} · {e['message']}" if det else e["message"]
            self.table.setItem(r, 6, item(det))
        self.table.setSortingEnabled(True)

    def _ask(self, ext, filt):
        default = os.path.join(self.ctx.default_output_dir(), f"koboconnector_rapport.{ext}")
        path, _ = QFileDialog.getSaveFileName(self, "KoboConnector", default, filt)
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return path

    def export_csv(self):
        path = self._ask("csv", "CSV (*.csv)")
        if path:
            H.export_csv(self._entries(), path)
            self.banner.show_message(tr("rep.saved", path=path), "success")

    def export_xlsx(self):
        path = self._ask("xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            H.export_xlsx(self._entries(), path)
        except ImportError:
            path = os.path.splitext(path)[0] + ".csv"
            H.export_csv(self._entries(), path)
        self.banner.show_message(tr("rep.saved", path=path), "success")

    def clear(self):
        if QMessageBox.question(self, "KoboConnector", tr("rep.clear_confirm")) == QMessageBox.StandardButton.Yes:
            self.ctx.history.clear()
            self.ctx.history_changed.emit()


# ======================================================================== paramètres
class SettingsPage(QWidget):
    def __init__(self, ctx, scheduler=None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.scheduler = scheduler
        root = QVBoxLayout(self)
        g1 = QGroupBox(tr("set.display"))
        f1 = QFormLayout(g1)
        self.lang = QComboBox()
        self.lang.addItem(tr("set.lang_auto"), "auto")
        self.lang.addItem("Français", "fr")
        self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(max(0, self.lang.findData(ctx.setting("language"))))
        f1.addRow(tr("set.language"), self.lang)
        f1.addRow("", hint(tr("set.lang_restart")))
        self.form_lang = QLineEdit(ctx.setting("form_language") or "")
        self.form_lang.setPlaceholderText(tr("set.form_lang_default") + " · English (en)")
        f1.addRow(tr("set.form_language"), self.form_lang)
        root.addWidget(g1)

        g2 = QGroupBox(tr("set.paths"))
        f2 = QFormLayout(g2)
        prow = QHBoxLayout()
        self.out_dir = QLineEdit(ctx.default_output_dir())
        prow.addWidget(self.out_dir, 1)
        prow.addWidget(button(tr("btn.browse"), "", self._browse))
        f2.addRow(tr("set.export_dir"), prow)
        f2.addRow("", hint(tr("set.data_dir", path=ctx.data_dir)))
        root.addWidget(g2)

        g3 = QGroupBox(tr("set.network"))
        f3 = QFormLayout(g3)
        self.timeout = QSpinBox()
        self.timeout.setRange(10, 600)
        self.timeout.setValue(ctx.setting("timeout"))
        self.page_size = QSpinBox()
        self.page_size.setRange(50, 1000)
        self.page_size.setSingleStep(50)
        self.page_size.setValue(ctx.setting("page_size"))
        self.delay = QSpinBox()
        self.delay.setRange(0, 10000)
        self.delay.setSingleStep(100)
        self.delay.setValue(ctx.setting("delay_ms"))
        self.constraints = QCheckBox(tr("set.check_constraints"))
        self.constraints.setChecked(ctx.setting("check_constraints"))
        f3.addRow(tr("set.timeout"), self.timeout)
        f3.addRow(tr("set.page_size"), self.page_size)
        f3.addRow(tr("set.delay"), self.delay)
        f3.addRow("", self.constraints)
        root.addWidget(g3)

        g4 = QGroupBox(tr("set.credentials"))
        f4 = QVBoxLayout(g4)
        f4.addWidget(button(tr("set.forget_all"), "danger", self._forget))
        root.addWidget(g4)
        self.banner = Banner()
        root.addWidget(self.banner)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("btn.save"), "primary", self.save))
        root.addLayout(row)
        root.addStretch(1)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("set.export_dir"), self.out_dir.text())
        if d:
            self.out_dir.setText(d)

    def save(self):
        c = self.ctx
        c.set_setting("language", self.lang.currentData())
        c.set_setting("form_language", self.form_lang.text().strip())
        c.set_setting("export_dir", self.out_dir.text().strip())
        c.set_setting("timeout", self.timeout.value())
        c.set_setting("page_size", self.page_size.value())
        c.set_setting("delay_ms", self.delay.value())
        c.set_setting("check_constraints", self.constraints.isChecked())
        c.asset_cache.clear()
        self.banner.show_message(tr("set.saved"), "success")

    def _forget(self):
        if QMessageBox.question(self, "KoboConnector", tr("set.forget_confirm")) != QMessageBox.StandardButton.Yes:
            return
        self.ctx.disconnect()
        for acc in self.ctx.accounts.accounts():
            self.ctx.accounts.delete_account(acc.id)
        self.ctx.connection_changed.emit()
        self.banner.show_message(tr("set.forgotten"), "success")


# ======================================================================== à propos
class AboutPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        root = QHBoxLayout(self)
        logo = QLabel()
        logo.setPixmap(QPixmap(os.path.join(PLUGIN_DIR, "icon.png")).scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio,
                                                                            Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(logo)
        col = QVBoxLayout()
        text = QTextBrowser()
        text.setOpenExternalLinks(True)
        text.setHtml(tr("about.text", version=ctx.version))
        col.addWidget(text, 1)
        row = QHBoxLayout()
        guide = os.path.join(PLUGIN_DIR, "docs", "USER_GUIDE.md")
        row.addWidget(button(tr("about.docs"), "secondary",
                             lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(guide))))
        row.addWidget(button(tr("about.log"), "", self._open_log))
        row.addStretch(1)
        col.addLayout(row)
        root.addLayout(col, 1)
        self.ctx = ctx

    def _open_log(self):
        if self.ctx.iface:
            from qgis.PyQt.QtWidgets import QDockWidget
            dock = self.ctx.iface.mainWindow().findChild(QDockWidget, "MessageLog")
            if dock:
                dock.show()
                dock.raise_()
