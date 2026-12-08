"""Erreurs métier de KoboConnector.

Chaque erreur porte un code stable (utilisé par l'interface pour choisir le message
traduit) et, si possible, le code HTTP d'origine. Le texte technique reste disponible
dans ``detail`` pour le journal, sans jamais contenir de jeton.
"""

from typing import Optional


class KoboError(Exception):
    """Erreur générique remontée par le client Kobo ou les moteurs."""

    def __init__(self, code: str, detail: str = "", status: Optional[int] = None):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.status = status

    def __str__(self) -> str:  # pragma: no cover - affichage
        base = self.code if not self.status else f"{self.code} (HTTP {self.status})"
        return f"{base}: {self.detail}" if self.detail else base


# Codes utilisés dans tout le plugin (clés de traduction "error.<code>")
AUTH = "auth"                    # 401, jeton refusé ou compte anonyme
FORBIDDEN = "forbidden"          # 403, droits insuffisants
NOT_FOUND = "not_found"          # 404
BAD_REQUEST = "bad_request"      # 400, données refusées par le serveur
DUPLICATE = "duplicate"          # 202, soumission identique déjà reçue
CONFLICT = "conflict"            # 409, instanceID déjà utilisé avec un autre contenu
SERVER = "server"                # 5xx
TIMEOUT = "timeout"
NETWORK = "network"              # DNS, SSL, connexion refusée
INSECURE = "insecure"            # URL http:// refusée
CANCELLED = "cancelled"
INVALID_RESPONSE = "invalid_response"
NOT_DEPLOYED = "not_deployed"


def code_for_status(status: int) -> str:
    if status == 401:
        return AUTH
    if status == 403:
        return FORBIDDEN
    if status == 404:
        return NOT_FOUND
    if status == 409:
        return CONFLICT
    if 400 <= status < 500:
        return BAD_REQUEST
    return SERVER
