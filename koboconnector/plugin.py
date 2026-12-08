"""Point d'entrée QGIS : menu, barre d'outils, fenêtre principale, synchronisation planifiée."""

import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .utils.i18n import detect_language, set_language

PLUGIN_DIR = os.path.dirname(__file__)


class KoboConnectorPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.ctx = None
        self.scheduler = None
        self.menu = "&KoboConnector"

    def initGui(self):  # noqa: N802
        icon = QIcon(os.path.join(PLUGIN_DIR, "icon.png"))
        self.action = QAction(icon, "KoboConnector", self.iface.mainWindow())
        self.action.setObjectName("KoboConnectorOpen")
        self.action.setToolTip("KoboConnector · Connect. Transfer. Synchronize.")
        self.action.triggered.connect(self.open)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToWebMenu(self.menu, self.action)

    def unload(self):
        if self.scheduler:
            self.scheduler.stop()
        if self.dialog:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None
        if self.action:
            self.iface.removePluginWebMenu(self.menu, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None

    def _context(self):
        if self.ctx is None:
            from .gui.context import AppContext
            from .gui.sync_page import SyncScheduler
            from qgis.core import QgsSettings
            set_language(detect_language(QgsSettings().value("koboconnector/language", "auto")))
            self.ctx = AppContext(self.iface)
            self.scheduler = SyncScheduler(self.ctx)
        return self.ctx

    def open(self):
        ctx = self._context()
        if self.dialog is None:
            from .gui.main_dialog import MainDialog
            self.dialog = MainDialog(ctx, self.scheduler, self.iface.mainWindow())
            self.dialog.connect_saved()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
