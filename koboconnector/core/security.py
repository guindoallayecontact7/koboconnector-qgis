"""Gestion des secrets : jetons API Kobo.

Règles :
- aucun jeton dans QgsSettings, les fichiers du plugin ou les journaux ;
- stockage durable uniquement dans le gestionnaire d'authentification de QGIS
  (base chiffrée par le mot de passe principal) ;
- option « ne pas mémoriser » : le jeton reste en mémoire le temps de la session QGIS.
"""

import re
from typing import Dict, Optional

_TOKEN_RE = re.compile(r"(Token\s+)[A-Za-z0-9_\-]{8,}", re.IGNORECASE)
_HEX40_RE = re.compile(r"\b[0-9a-f]{40}\b", re.IGNORECASE)


def mask_token(token: str) -> str:
    """Affichage masqué : quatre derniers caractères seulement."""
    token = token or ""
    if len(token) <= 4:
        return "•" * len(token)
    return "•" * 8 + token[-4:]


def redact(text: str, secrets=()) -> str:
    """Retire de ``text`` tout ce qui ressemble à un jeton Kobo (40 caractères hexadécimaux,
    en-tête ``Token xxx``) ainsi que les secrets passés explicitement."""
    if not text:
        return text
    out = str(text)
    for s in secrets:
        if s and len(s) >= 6:
            out = out.replace(s, "***")
    out = _TOKEN_RE.sub(r"\1***", out)
    return _HEX40_RE.sub("***", out)


class SecretStore:
    """Interface minimale d'un coffre à jetons."""

    persistent = False

    def get(self, ref: str) -> Optional[str]:
        raise NotImplementedError

    def set(self, ref: Optional[str], name: str, token: str) -> str:
        """Enregistre le jeton, renvoie la référence à conserver dans les réglages."""
        raise NotImplementedError

    def delete(self, ref: str) -> None:
        raise NotImplementedError


class MemorySecretStore(SecretStore):
    """Jetons gardés en mémoire uniquement (session QGIS ou tests)."""

    def __init__(self):
        self._data: Dict[str, str] = {}
        self._n = 0

    def get(self, ref):
        return self._data.get(ref)

    def set(self, ref, name, token):
        if not ref:
            self._n += 1
            ref = f"mem:{self._n}"
        self._data[ref] = token
        return ref

    def delete(self, ref):
        self._data.pop(ref, None)


class QgsAuthSecretStore(SecretStore):
    """Jetons dans le gestionnaire d'authentification de QGIS.

    Méthode « APIHeader » (en-tête HTTP) si elle est disponible, sinon « Basic » avec le
    jeton dans le champ mot de passe. QGIS demande le mot de passe principal à la
    première écriture ou lecture si besoin."""

    persistent = True
    HEADER = "Authorization"

    def __init__(self):
        from qgis.core import QgsApplication
        self._am = QgsApplication.authManager()

    def available(self) -> bool:
        try:
            return not self._am.isDisabled()
        except Exception:  # pragma: no cover
            return False

    def _method(self) -> str:
        keys = list(self._am.authMethodsKeys())
        return "APIHeader" if "APIHeader" in keys else "Basic"

    def get(self, ref):
        from qgis.core import QgsAuthMethodConfig
        if not ref:
            return None
        cfg = QgsAuthMethodConfig()
        if not self._am.loadAuthenticationConfig(ref, cfg, True):
            return None
        if cfg.method() == "APIHeader":
            value = cfg.config(self.HEADER, "")
            return value[6:].strip() if value.lower().startswith("token ") else value.strip() or None
        return cfg.config("password", "") or None

    def set(self, ref, name, token):
        from qgis.core import QgsAuthMethodConfig
        cfg = QgsAuthMethodConfig()
        if ref and self._am.loadAuthenticationConfig(ref, cfg, False):
            pass
        else:
            cfg = QgsAuthMethodConfig()
            cfg.setMethod(self._method())
        cfg.setName(f"KoboConnector – {name}")
        if cfg.method() == "APIHeader":
            cfg.setConfigMap({self.HEADER: f"Token {token}"})
        else:
            cfg.setConfig("username", "token")
            cfg.setConfig("password", token)
            cfg.setConfig("realm", "")
        ok = (self._am.updateAuthenticationConfig(cfg) if cfg.id()
              else self._am.storeAuthenticationConfig(cfg))
        if isinstance(ok, tuple):  # certaines liaisons renvoient (bool, cfg)
            ok, cfg = ok[0], ok[1] if len(ok) > 1 else cfg
        if not ok or not cfg.id():
            raise RuntimeError("Le gestionnaire d'authentification QGIS a refusé l'enregistrement "
                               "(mot de passe principal non saisi ?).")
        return cfg.id()

    def delete(self, ref):
        if ref:
            self._am.removeAuthenticationConfig(ref)
