"""Page Formulaires Kobo : liste, recherche, filtres et structure XLSForm."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QSplitter, QTextBrowser, QTreeWidget,
                                 QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.asset_manager import AssetSummary, parse_form
from ..utils.i18n import error_text, tr
from ..workers.tasks import run_task
from .widgets import Banner, ProgressPanel, button, item, label, make_table, section, short_date


def status_text(f: AssetSummary) -> str:
    if f.status == "archived" or (f.deployed and not f.active):
        return tr("status.archived")
    return tr("status.deployed") if f.deployed else tr("status.draft")


class FormsPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("forms.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.fill)
        self.status = QComboBox()
        for key in ("forms.filter_all", "forms.filter_deployed", "forms.filter_draft", "forms.filter_archived"):
            self.status.addItem(tr(key), key)
        self.status.currentIndexChanged.connect(self.fill)
        self.refresh_btn = button(tr("btn.refresh"), "", self.refresh, "refresh")
        bar.addWidget(self.search, 1)
        bar.addWidget(self.status)
        bar.addWidget(self.refresh_btn)
        root.addLayout(bar)
        self.count = label("", "Hint")
        root.addWidget(self.count)
        self.banner = Banner()
        root.addWidget(self.banner)
        self.progress = ProgressPanel()
        root.addWidget(self.progress)

        split = QSplitter(Qt.Orientation.Vertical)
        cols = ["forms.col.name", "forms.col.uid", "forms.col.status", "forms.col.subs", "forms.col.last",
                "forms.col.modified", "forms.col.created", "forms.col.owner"]
        self.table = make_table([tr(c) for c in cols], sortable=True)
        self.table.setColumnWidth(0, 280)
        self.table.setColumnWidth(1, 190)
        for col, width in ((2, 110), (3, 120), (4, 180), (5, 150), (6, 150)):
            self.table.setColumnWidth(col, width)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.itemDoubleClicked.connect(lambda *_: self._use("export"))
        split.addWidget(self.table)

        detail = QWidget()
        dl = QVBoxLayout(detail)
        dl.setContentsMargins(0, 6, 0, 0)
        head = QHBoxLayout()
        self.detail_title = section(tr("forms.structure"))
        head.addWidget(self.detail_title, 1)
        self.exp_btn = button(tr("forms.use_export"), "primary", lambda: self._use("export"))
        self.imp_btn = button(tr("forms.use_import"), "secondary", lambda: self._use("import"))
        head.addWidget(self.exp_btn)
        head.addWidget(self.imp_btn)
        dl.addLayout(head)
        self.desc = QTextBrowser()
        self.desc.setMaximumHeight(60)
        dl.addWidget(self.desc)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("forms.q.label"), tr("forms.q.name"), tr("forms.q.type"),
                                   tr("forms.q.required"), tr("forms.q.constraint"), tr("forms.q.choices")])
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 160)
        self.tree.setAlternatingRowColors(True)
        dl.addWidget(self.tree, 1)
        split.addWidget(detail)
        split.setSizes([300, 320])
        root.addWidget(split, 1)
        self._set_detail_enabled(False)
        ctx.forms_changed.connect(self.fill)
        self.fill()

    # ------------------------------------------------------------------
    def refresh(self):
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "warning")
            return
        client = self.ctx.new_client()
        self.progress.start(tr("common.loading"), busy=True)

        def work(task):
            client.cancelled = task.isCanceled
            return [AssetSummary.from_api(a) for a in client.list_assets()]

        def done(forms):
            self.progress.finish()
            self.ctx.asset_cache.clear()
            self.ctx.set_forms(forms)

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")

        task = run_task(tr("common.loading"), work, done, fail)
        self.progress.cancel_requested.connect(task.cancel)

    def _visible(self, f: AssetSummary) -> bool:
        key = self.status.currentData()
        st = status_text(f)
        if key == "forms.filter_deployed" and st != tr("status.deployed"):
            return False
        if key == "forms.filter_draft" and st != tr("status.draft"):
            return False
        if key == "forms.filter_archived" and st != tr("status.archived"):
            return False
        return f.matches(self.search.text())

    def fill(self, *_):
        if not self.ctx.connected:
            self.banner.show_message(tr("common.need_connection"), "info")
        else:
            self.banner.clear_message()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        shown = [f for f in self.ctx.forms if self._visible(f)]
        for f in shown:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, item(f.name, f.uid))
            self.table.setItem(r, 1, item(f.uid))
            self.table.setItem(r, 2, item(status_text(f), color="#167A52" if f.deployed and f.active else "#5F6B7A"))
            self.table.setItem(r, 3, item(f.submission_count, align_right=True))
            self.table.setItem(r, 4, item(short_date(f.last_submission)))
            self.table.setItem(r, 5, item(short_date(f.date_modified)))
            self.table.setItem(r, 6, item(short_date(f.date_created)))
            self.table.setItem(r, 7, item(f.owner))
        self.table.setSortingEnabled(True)
        self.count.setText(tr("forms.count", n=len(shown)))

    def current_uid(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        it = self.table.item(rows[0].row(), 0)
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _set_detail_enabled(self, on):
        self.exp_btn.setEnabled(on)
        self.imp_btn.setEnabled(on)

    def _on_select(self):
        uid = self.current_uid()
        self.tree.clear()
        self.desc.clear()
        self._set_detail_enabled(bool(uid))
        if not uid:
            return
        f = self.ctx.form(uid)
        self.detail_title.setText(f"{tr('forms.structure')} · {f.name if f else uid}")
        self.desc.setPlainText(f.description if f and f.description else "")
        if uid in self.ctx.asset_cache:
            self._show_structure(self.ctx.asset_cache[uid])
            return
        client = self.ctx.new_client()
        self.progress.start(tr("forms.loading_detail"), busy=True, cancelable=False)

        def done(asset):
            self.progress.finish()
            self.ctx.asset_cache[uid] = asset
            if self.current_uid() == uid:
                self._show_structure(asset)

        def fail(exc):
            self.progress.finish()
            self.banner.show_message(error_text(exc), "error")

        run_task(tr("forms.loading_detail"), lambda t: client.get_asset(uid), done, fail)

    def _show_structure(self, asset):
        form = parse_form(asset, self.ctx.setting("form_language") or None)
        self.tree.clear()
        groups = {}
        for q in form.questions:
            parent_path = "/".join(q.xpath.split("/")[:-1])
            parent = self.tree.invisibleRootItem()
            if parent_path:
                acc = ""
                for part in parent_path.split("/"):
                    acc = f"{acc}/{part}" if acc else part
                    if acc not in groups:
                        g = QTreeWidgetItem([part, acc, "group", "", "", ""])
                        f = g.font(0)
                        f.setBold(True)
                        g.setFont(0, f)
                        parent.addChild(g)
                        groups[acc] = g
                    parent = groups[acc]
            choices = ", ".join(c.name for c in q.choices[:12]) + ("…" if len(q.choices) > 12 else "")
            node = QTreeWidgetItem([q.label, q.name, q.type + (tr("forms.repeat") if q.in_repeat else ""),
                                    tr("common.yes") if q.required else "", q.constraint, choices])
            node.setToolTip(0, q.hint or q.label)
            parent.addChild(node)
        self.tree.expandAll()

    def _use(self, target):
        uid = self.current_uid()
        if uid:
            self.ctx.open_page.emit(target, uid)
