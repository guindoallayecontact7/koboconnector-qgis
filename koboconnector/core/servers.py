"""Serveurs KoboToolbox connus et règles d'adresse.

Faits vérifiés le 08/12/2026 (schéma OpenAPI du serveur et essais en lecture) :
- l'API KPI v2 est servie par le serveur de formulaires (kf / eu) ;
- l'envoi de soumissions OpenRosa (``POST /submission``) n'existe que sur le serveur
  de collecte KoboCAT (kc / kc-eu), qui accepte l'en-tête ``Authorization: Token``.
"""

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

from .errors import INSECURE, KoboError


@dataclass(frozen=True)
class ServerPreset:
    key: str
    label: str
    kpi_url: str
    kc_url: str


PRESETS = (
    ServerPreset("global", "KoboToolbox Global", "https://kf.kobotoolbox.org", "https://kc.kobotoolbox.org"),
    ServerPreset("eu", "KoboToolbox EU", "https://eu.kobotoolbox.org", "https://kc-eu.kobotoolbox.org"),
)
CUSTOM = "custom"


def preset(key: str) -> Optional[ServerPreset]:
    return next((p for p in PRESETS if p.key == key), None)


def normalize_url(url: str, allow_http: bool = False) -> str:
    """Nettoie une adresse saisie et refuse le HTTP non chiffré (sauf exception explicite,
    réservée aux serveurs de test locaux)."""
    url = (url or "").strip().rstrip("/")
    if not url:
        raise KoboError(INSECURE, "Adresse de serveur vide.")
    if "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    if parts.scheme not in ("https", "http") or not parts.netloc:
        raise KoboError(INSECURE, f"Adresse de serveur invalide : {url}")
    if parts.scheme == "http" and not (allow_http or parts.hostname in ("localhost", "127.0.0.1")):
        raise KoboError(INSECURE, "Les échanges avec Kobo doivent passer par HTTPS.")
    # On garde un éventuel préfixe de chemin (serveur installé sous /kobo par exemple).
    return f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/")


def guess_kc_url(kpi_url: str) -> str:
    """Déduit l'adresse du serveur de collecte à partir du serveur de formulaires.

    Pour les serveurs officiels la règle est connue. Pour un serveur privé on applique
    la convention kf. -> kc. de l'installation standard (kobo-install) ; l'adresse réelle
    est ensuite confirmée par ``KoboClient.discover_kc_url`` à partir d'un formulaire."""
    kpi_url = kpi_url.rstrip("/")
    for p in PRESETS:
        if kpi_url == p.kpi_url:
            return p.kc_url
    parts = urlparse(kpi_url)
    host = parts.netloc
    if host.startswith("kf."):
        host = "kc." + host[3:]
    elif host.startswith("eu."):
        host = "kc-eu." + host[3:]
    return f"{parts.scheme}://{host}{parts.path}".rstrip("/")


def kc_url_from_links(links: dict) -> Optional[str]:
    """Extrait l'hôte KoboCAT des liens de téléchargement d'un formulaire déployé
    (``deployment__data_download_links`` pointe vers kc.* sur les serveurs vérifiés)."""
    for key in ("csv_legacy", "xls_legacy", "zip_legacy", "kml_legacy"):
        url = (links or {}).get(key)
        if url:
            parts = urlparse(url)
            if parts.scheme and parts.netloc:
                return f"{parts.scheme}://{parts.netloc}"
    return None
