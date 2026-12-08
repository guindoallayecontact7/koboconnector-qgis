"""Fenêtre principale : navigation latérale + pages."""


from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QStackedWidget,
                                 QVBoxLayout, QWidget)

from ..utils.i18n import tr
from .connection_page import ConnectionPage
from .export_wizard import ExportWizard
from .forms_page import FormsPage
from .import_page import ImportPage
from .monitor_page import MonitorPage
from .publish_page import PublishPage
from .pages import AboutPage, DashboardPage, MappingPage, ReportsPage, SettingsPage
from .style import QSS
from .sync_page import SyncPage
from .widgets import icon, label, repolish

PAGES = [("dashboard", "nav.dashboard", "dashboard"), ("connection", "nav.connection", "link"),
         ("forms", "nav.forms", "form"), ("export", "nav.export", "upload"), ("import", "nav.import", "download"),
         ("mapping", "nav.mapping", "mapping"), ("sync", "nav.sync", "sync"), ("monitor", "nav.monitor", "check"),
         ("publish", "nav.publish", "globe"),
         ("reports", "nav.reports", "report"),
         ("settings", "nav.settings", "settings"), ("about", "nav.about", "info")]


class MainDialog(QDialog):
    def __init__(self, ctx, scheduler=None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("KoboConnectorMain")
        self.setWindowTitle(f"KoboConnector {ctx.version}")
        self.setWindowIcon(icon("logo"))
        self.setStyleSheet(QSS)
        self.resize(1180, 760)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinMaxButtonsHint)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(285)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 16, 0, 12)
        brand = QHBoxLayout()
        brand.setContentsMargins(14, 0, 6, 10)
        logo = QLabel()
        logo.setPixmap(icon("logo").pixmap(36, 36))
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        bcol.addWidget(label("KoboConnector", "Brand"))
        bcol.addWidget(label(tr("app.slogan"), "Slogan"))
        brand.addLayout(bcol, 1)
        sl.addLayout(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.TextElideMode.ElideRight)
        sl.addWidget(self.nav, 1)
        sl.addWidget(label(f"v{ctx.version} · Allaye GUINDO", "Slogan"), 0, Qt.AlignmentFlag.AlignHCenter)
        root.addWidget(side)

        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        header = QWidget()
        header.setObjectName("Header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(22, 14, 22, 12)
        self.title = label("", "PageTitle")
        hl.addWidget(self.title, 1)
        self.badge = label("", "ConnBadge")
        hl.addWidget(self.badge)
        ml.addWidget(header)
        self.stack = QStackedWidget()
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(22, 14, 22, 16)
        cl.addWidget(self.stack)
        ml.addWidget(content, 1)
        root.addWidget(main, 1)

        self.pages = {
            "dashboard": DashboardPage(ctx),
            "connection": ConnectionPage(ctx),
            "forms": FormsPage(ctx),
            "export": ExportWizard(ctx),
            "import": ImportPage(ctx),
            "mapping": MappingPage(ctx),
            "sync": SyncPage(ctx, scheduler),
            "monitor": MonitorPage(ctx),
            "publish": PublishPage(ctx),
            "reports": ReportsPage(ctx),
            "settings": SettingsPage(ctx, scheduler),
            "about": AboutPage(ctx),
        }
        self.keys = []
        for key, tkey, ic in PAGES:
            it = QListWidgetItem(icon(ic), tr(tkey))
            self.nav.addItem(it)
            self.stack.addWidget(self.pages[key])
            self.keys.append(key)
        self.nav.currentRowChanged.connect(self._on_nav)
        ctx.open_page.connect(self.open_page)
        ctx.connection_changed.connect(self._update_badge)
        self._update_badge()
        start = "dashboard" if ctx.connected or ctx.accounts.accounts() else "connection"
        self.open_page(start, None)

    def _on_nav(self, row):
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        self.title.setText(tr(PAGES[row][1]))
        key = self.keys[row]
        if key == "mapping":
            self.pages["mapping"].refresh()
        elif key == "sync":
            self.pages["sync"].reload_layers()
        elif key in ("monitor", "publish"):
            self.pages[key].reload_layers()

    def open_page(self, key, arg=None):
        if key not in self.keys:
            return
        self.nav.setCurrentRow(self.keys.index(key))
        if arg:
            if key == "export":
                self.pages["export"].preselect_form(arg)
            elif key == "import":
                self.pages["import"].preselect_form(arg)

    def _update_badge(self):
        if self.ctx.connected:
            self.badge.setText(tr("app.connected_as", user=self.ctx.username,
                                  server=self.ctx.account.server_url.replace("https://", "")))
            self.badge.setProperty("state", "on")
        else:
            self.badge.setText(tr("app.not_connected"))
            self.badge.setProperty("state", "")
        repolish(self.badge)

    def connect_saved(self):
        acc = self.ctx.accounts.active()
        if acc and not self.ctx.connected and self.ctx.accounts.has_token(acc):
            self.pages["connection"].connect_saved(acc)
