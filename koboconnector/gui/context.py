"""État partagé par toutes les pages : compte actif, formulaires, historique, réglages."""

import os
from typing import Dict, List, Optional

from qgis.core import QgsApplication, QgsSettings
from qgis.PyQt.QtCore import QObject, pyqtSignal

from .. import __version__
from ..core.api_client import KoboClient
from ..core.asset_manager import AssetSummary
from ..core.authentication import Account, AccountManager
from ..core.history import History
from ..core.security import QgsAuthSecretStore
from ..utils.logger import log

DEFAULTS = {
    "language": "auto",
    "form_language": "",
    "export_dir": "",
    "timeout": 60,
    "page_size": 300,
    "delay_ms": 0,
    "check_constraints": True,
    "sync_auto": False,
    "sync_minutes": 15,
    "qc_max_accuracy_m": 20,
    "qc_min_duration_min": 5,
    "qc_max_duration_min": 180,
    "qc_duplicate_m": 10,
    "pub_mode": "grid",
    "pub_distance_m": 250,
    "pub_min_count": 5,
}


class AppContext(QObject):
    connection_changed = pyqtSignal()
    forms_changed = pyqtSignal()
    history_changed = pyqtSignal()
    open_page = pyqtSignal(str, object)   # (clé de page, argument)

    def __init__(self, iface=None):
        super().__init__()
        self.iface = iface
        self.version = __version__
        self.qsettings = QgsSettings()
        self.data_dir = os.path.join(QgsApplication.qgisSettingsDirPath(), "koboconnector")
        os.makedirs(self.data_dir, exist_ok=True)
        self.journal_dir = os.path.join(self.data_dir, "exports")
        self.template_dir = os.path.join(self.data_dir, "templates")
        os.makedirs(self.template_dir, exist_ok=True)
        store = None
        try:
            s = QgsAuthSecretStore()
            store = s if s.available() else None
        except Exception as exc:  # pragma: no cover
            log("warning", f"Gestionnaire d'authentification indisponible : {exc}")
        self.accounts = AccountManager(self.qsettings, store, version=__version__)
        self.history = History(self.data_dir)
        self.account: Optional[Account] = None
        self.username: str = ""
        self.forms: List[AssetSummary] = []
        self.asset_cache: Dict[str, dict] = {}

    # ---------------------------------------------------------------- réglages
    def setting(self, key: str):
        default = DEFAULTS.get(key)
        v = self.qsettings.value(f"koboconnector/{key}", default)
        if isinstance(default, bool):
            return v in (True, "true", "True", 1, "1")
        if isinstance(default, int):
            try:
                return int(v)
            except (TypeError, ValueError):
                return default
        return v if v is not None else default

    def set_setting(self, key: str, value):
        self.qsettings.setValue(f"koboconnector/{key}", value)

    def default_output_dir(self) -> str:
        d = self.setting("export_dir") or os.path.join(os.path.expanduser("~"), "Documents", "KoboConnector")
        return d

    # ---------------------------------------------------------------- connexion
    @property
    def connected(self) -> bool:
        return self.account is not None and bool(self.username)

    def new_client(self, account: Optional[Account] = None) -> KoboClient:
        """Client neuf pour une tâche d'arrière-plan (une session HTTP par tâche).
        À appeler dans le fil principal : la lecture du jeton passe par QgsAuthManager."""
        acc = account or self.account
        if acc is None:
            from ..core.errors import AUTH, KoboError
            raise KoboError(AUTH, "no account")
        token = self.accounts.token(acc)
        if not token:
            from ..core.errors import AUTH, KoboError
            raise KoboError(AUTH, "no token")
        return KoboClient(acc.server_url, token, kc_url=acc.kc_url or None, timeout=self.setting("timeout"),
                          version=self.version)

    def set_connected(self, account: Account, username: str):
        self.account = account
        self.username = username
        self.accounts.set_active(account.id)
        self.connection_changed.emit()

    def disconnect(self):
        self.account = None
        self.username = ""
        self.forms = []
        self.asset_cache.clear()
        self.connection_changed.emit()
        self.forms_changed.emit()

    def set_forms(self, forms: List[AssetSummary]):
        self.forms = forms
        self.forms_changed.emit()

    def form(self, uid: str) -> Optional[AssetSummary]:
        return next((f for f in self.forms if f.uid == uid), None)

    def add_history(self, kind: str, **kw):
        acc = self.account.name if self.account else ""
        e = self.history.add(kind, account=acc, **kw)
        self.history_changed.emit()
        return e

    def message(self, text: str, level: str = "info", duration: int = 6):
        if not self.iface:
            return
        from qgis.core import Qgis
        lvl = {"info": Qgis.MessageLevel.Info, "success": Qgis.MessageLevel.Success, "warning": Qgis.MessageLevel.Warning,
               "error": Qgis.MessageLevel.Critical}.get(level, Qgis.MessageLevel.Info)
        self.iface.messageBar().pushMessage("KoboConnector", text, lvl, duration)
