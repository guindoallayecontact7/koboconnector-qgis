"""Comptes KoboToolbox enregistrés.

Les réglages non sensibles (nom, serveur, utilisateur) vont dans un stockage clé/valeur
(QgsSettings dans QGIS, dictionnaire en test). Le jeton ne passe que par un
``SecretStore`` : gestionnaire d'authentification QGIS ou mémoire de session.
"""

import json
import logging
import uuid
from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional

from .api_client import KoboClient
from .security import MemorySecretStore, SecretStore

SETTINGS_KEY = "koboconnector/accounts"
ACTIVE_KEY = "koboconnector/active_account"


@dataclass
class Account:
    id: str
    name: str
    server_key: str          # global / eu / custom
    server_url: str
    kc_url: str = ""
    username: str = ""
    secret_ref: str = ""     # référence QgsAuthManager (authcfg) ou "mem:n"
    remember: bool = True
    last_ok: str = ""


class DictSettings:
    """Remplaçant de QgsSettings pour les tests."""

    def __init__(self):
        self.data: Dict[str, object] = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value

    def remove(self, key):
        self.data.pop(key, None)


class AccountManager:
    def __init__(self, settings, persistent_store: Optional[SecretStore] = None,
                 client_factory: Callable[..., KoboClient] = KoboClient, version: str = ""):
        self.settings = settings
        self.persistent = persistent_store
        self.session_store = MemorySecretStore()
        self.client_factory = client_factory
        self.version = version
        self._clients: Dict[str, KoboClient] = {}

    # ------------------------------------------------------------ comptes
    def accounts(self) -> List[Account]:
        raw = self.settings.value(SETTINGS_KEY, "[]") or "[]"
        try:
            items = json.loads(raw) if isinstance(raw, str) else []
        except ValueError:
            items = []
        out = []
        for it in items:
            try:
                out.append(Account(**{k: v for k, v in it.items() if k in Account.__dataclass_fields__}))
            except TypeError:
                continue
        return out

    def _save(self, accounts: List[Account]):
        self.settings.setValue(SETTINGS_KEY, json.dumps([asdict(a) for a in accounts], ensure_ascii=False))

    def get(self, account_id: str) -> Optional[Account]:
        return next((a for a in self.accounts() if a.id == account_id), None)

    def active(self) -> Optional[Account]:
        aid = self.settings.value(ACTIVE_KEY, "") or ""
        acc = self.get(aid) if aid else None
        if acc is None:
            lst = self.accounts()
            acc = lst[0] if lst else None
        return acc

    def set_active(self, account_id: str):
        self.settings.setValue(ACTIVE_KEY, account_id)

    def _store_for(self, acc: Account) -> SecretStore:
        if not acc.remember or self.persistent is None:
            return self.session_store
        return self.persistent

    def save_account(self, name: str, server_key: str, server_url: str, token: str, kc_url: str = "",
                     username: str = "", remember: bool = True, account_id: Optional[str] = None) -> Account:
        accounts = self.accounts()
        acc = next((a for a in accounts if a.id == account_id), None) if account_id else None
        if acc is None:
            acc = Account(id=uuid.uuid4().hex[:12], name=name, server_key=server_key, server_url=server_url)
            accounts.append(acc)
        old_store, old_ref = (self._store_for(acc), acc.secret_ref) if acc.secret_ref else (None, "")
        if not token:
            remember = acc.remember if acc.secret_ref else remember  # sans nouveau jeton, on garde le coffre
        acc.name, acc.server_key, acc.server_url = name, server_key, server_url
        acc.kc_url, acc.username, acc.remember = kc_url, username or acc.username, remember
        if token:
            use_persistent = remember and self.persistent is not None
            store = self.persistent if use_persistent else self.session_store
            reuse = old_ref if (old_store is store) else None
            acc.secret_ref = store.set(reuse, name, token)
            if old_store is not None and old_store is not store and old_ref:
                old_store.delete(old_ref)
        self._save(accounts)
        self._clients.pop(acc.id, None)
        return acc

    def update(self, acc: Account):
        accounts = [acc if a.id == acc.id else a for a in self.accounts()]
        self._save(accounts)

    def delete_account(self, account_id: str):
        accounts = self.accounts()
        acc = next((a for a in accounts if a.id == account_id), None)
        if acc is None:
            return
        if acc.secret_ref:
            try:
                self._store_for(acc).delete(acc.secret_ref)
            except Exception as exc:  # jeton déjà absent du coffre : le compte est supprimé quand même
                logging.getLogger("KoboConnector").debug("suppression du jeton : %s", type(exc).__name__)
        self._save([a for a in accounts if a.id != account_id])
        self._clients.pop(account_id, None)
        if (self.settings.value(ACTIVE_KEY, "") or "") == account_id:
            self.settings.remove(ACTIVE_KEY)

    def token(self, acc: Account) -> Optional[str]:
        if not acc.secret_ref:
            return None
        return self._store_for(acc).get(acc.secret_ref)

    def has_token(self, acc: Account) -> bool:
        try:
            return bool(self.token(acc))
        except Exception:
            return False

    # ------------------------------------------------------------ sessions
    def client(self, acc: Account, **kwargs) -> KoboClient:
        """Client prêt à l'emploi (réutilisé tant que le compte ne change pas)."""
        if acc.id in self._clients and not kwargs:
            return self._clients[acc.id]
        token = self.token(acc)
        if not token:
            from .errors import AUTH, KoboError
            raise KoboError(AUTH, "Aucun jeton disponible pour ce compte.")
        c = self.client_factory(acc.server_url, token, kc_url=acc.kc_url or None, version=self.version, **kwargs)
        if not kwargs:
            self._clients[acc.id] = c
        return c

    def disconnect(self, account_id: Optional[str] = None):
        if account_id:
            self._clients.pop(account_id, None)
        else:
            self._clients.clear()

    def is_connected(self, account_id: str) -> bool:
        c = self._clients.get(account_id)
        return bool(c and c.username)
