"""Client HTTP KoboToolbox (API KPI v2 + envoi OpenRosa).

Endpoints utilisés, tous vérifiés dans le schéma OpenAPI du serveur (08/12/2026) :

- ``GET  /me/``                               compte du jeton (profil anonyme si jeton invalide)
- ``GET  /api/v2/assets/``                    formulaires (``q``, ``limit``, ``start``, ``ordering``)
- ``GET  /api/v2/assets/{uid}/``              détail : ``content.survey``, ``content.choices``,
                                              ``content.settings.id_string``, ``permissions``...
- ``GET  /api/v2/assets/{uid}/data/``         soumissions (``query``, ``fields``, ``sort``,
                                              ``start``, ``limit`` <= 1000)
- ``PATCH /api/v2/assets/{uid}/data/bulk/``   modification de champs de soumissions existantes
- ``POST {kc}/submission``                    nouvelle soumission JSON ``{"id", "submission"}``
                                              (KoboCAT uniquement). 201 créée, 202 doublon exact,
                                              409 instanceID déjà utilisé avec un autre contenu.

Le client ne dépend pas de QGIS : il est testé avec une session simulée.
"""

import json
import time
from typing import Callable, Dict, Iterator, List, Optional
from urllib.parse import quote

from . import errors as E
from .errors import KoboError
from .security import redact
from .servers import guess_kc_url, kc_url_from_links, normalize_url

try:  # requests est livré avec QGIS sous Windows
    import requests
except ImportError:  # pragma: no cover
    requests = None

USER_AGENT = "KoboConnector-QGIS"
RETRY_STATUS = (502, 503, 504)


class KoboClient:
    def __init__(self, server_url: str, token: str, kc_url: Optional[str] = None,
                 timeout: float = 60.0, retries: int = 3, session=None,
                 allow_http: bool = False, sleep: Callable[[float], None] = time.sleep,
                 cancelled: Callable[[], bool] = lambda: False, version: str = ""):
        self.base = normalize_url(server_url, allow_http)
        self.kc_url = normalize_url(kc_url, allow_http) if kc_url else guess_kc_url(self.base)
        self._token = (token or "").strip()
        self.timeout = timeout
        self.retries = max(0, retries)
        self._sleep = sleep
        self.cancelled = cancelled
        if session is None:
            if requests is None:  # pragma: no cover
                raise KoboError(E.NETWORK, "Le module requests est introuvable dans ce QGIS.")
            session = requests.Session()
        self.session = session
        self.session.headers.update({
            "Authorization": f"Token {self._token}",
            "Accept": "application/json",
            "User-Agent": f"{USER_AGENT}/{version}" if version else USER_AGENT,
        })
        self.username: Optional[str] = None

    # ------------------------------------------------------------------ bas niveau
    def _url(self, path_or_url: str, base: Optional[str] = None) -> str:
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        return (base or self.base) + path_or_url

    def _safe(self, text: str) -> str:
        return redact(text, (self._token,))

    def request(self, method: str, path: str, *, params=None, json_body=None, base=None,
                ok=(200,), retry: bool = True, headers=None):
        """Envoie une requête, réessaie sur 502/503/504 et coupures réseau, convertit
        les erreurs en ``KoboError``. Renvoie l'objet réponse."""
        url = self._url(path, base)
        attempts = (self.retries + 1) if retry else 1
        last_exc: Optional[Exception] = None
        for attempt in range(attempts):
            if self.cancelled():
                raise KoboError(E.CANCELLED)
            try:
                resp = self.session.request(method, url, params=params, json=json_body,
                                            timeout=self.timeout, headers=headers)
            except Exception as exc:  # requests.Timeout, ConnectionError, SSLError...
                name = type(exc).__name__
                code = E.TIMEOUT if "Timeout" in name else E.NETWORK
                last_exc = KoboError(code, self._safe(f"{name}: {exc}"))
                if attempt + 1 < attempts:
                    self._sleep(min(2 ** attempt * 2, 20))
                    continue
                raise last_exc
            if resp.status_code in ok:
                return resp
            if resp.status_code in RETRY_STATUS and attempt + 1 < attempts:
                self._sleep(min(2 ** attempt * 2, 20))
                continue
            raise KoboError(E.code_for_status(resp.status_code),
                            self._safe(_short_body(resp)), resp.status_code)
        raise last_exc or KoboError(E.NETWORK)  # pragma: no cover

    def get_json(self, path: str, params=None, base=None):
        resp = self.request("GET", path, params=params, base=base)
        try:
            return resp.json()
        except ValueError:
            raise KoboError(E.INVALID_RESPONSE, self._safe(_short_body(resp)), resp.status_code)

    def paginate(self, path: str, params: Optional[dict] = None, page_size: int = 300,
                 max_items: Optional[int] = None) -> Iterator[dict]:
        """Parcourt une liste paginée (``count/next/results``) en suivant ``next``."""
        params = dict(params or {})
        params.setdefault("limit", page_size)
        url, n = path, 0
        while url:
            page = self.get_json(url, params)
            if not isinstance(page, dict):
                raise KoboError(E.INVALID_RESPONSE, "Réponse paginée inattendue.")
            for item in page.get("results") or []:
                yield item
                n += 1
                if max_items and n >= max_items:
                    return
            url = page.get("next")
            params = None  # l'URL suivante porte déjà ses paramètres

    # ------------------------------------------------------------------ compte
    def me(self) -> dict:
        data = self.get_json("/me/")
        username = data.get("username") if isinstance(data, dict) else None
        if not username or username == "AnonymousUser":
            # Avec un jeton refusé, /me/ peut répondre 200 avec un profil anonyme.
            raise KoboError(E.AUTH, "Le serveur ne reconnaît pas ce jeton (profil anonyme).", 401)
        self.username = username
        return data

    def test_connection(self) -> dict:
        """Vérifie le jeton et la lecture des formulaires. Renvoie un résumé."""
        me = self.me()
        page = self.get_json("/api/v2/assets/", {"asset_type": "survey", "limit": 1})
        return {"username": me.get("username"), "name": " ".join(
                    x for x in (me.get("first_name"), me.get("last_name")) if x),
                "server": self.base, "kc_url": self.kc_url,
                "form_count": page.get("count") if isinstance(page, dict) else None}

    # ------------------------------------------------------------------ formulaires
    def list_assets(self, page_size: int = 200) -> List[dict]:
        """Tous les formulaires (projets) visibles. La recherche se fait ensuite côté
        plugin, sur le nom, l'identifiant et la description."""
        params = {"q": "asset_type:survey", "ordering": "-date_modified"}
        return list(self.paginate("/api/v2/assets/", params, page_size))

    def get_asset(self, uid: str) -> dict:
        return self.get_json(f"/api/v2/assets/{quote(uid, safe='')}/")

    def discover_kc_url(self, asset: dict) -> str:
        found = kc_url_from_links(asset.get("deployment__data_download_links") or {})
        if found:
            self.kc_url = found
        return self.kc_url

    @staticmethod
    def user_permissions(asset: dict, username: str) -> set:
        """Droits du compte sur un formulaire (codenames : view_submissions, add_submissions...)."""
        perms = set()
        for p in asset.get("permissions") or []:
            user = (p.get("user") or "").rstrip("/").rsplit("/", 1)[-1]
            code = (p.get("permission") or "").rstrip("/").rsplit("/", 1)[-1]
            if user in (username, "AnonymousUser"):
                perms.add(code)
        if asset.get("owner__username") == username:
            perms.update({"view_asset", "change_asset", "view_submissions", "add_submissions",
                          "change_submissions", "validate_submissions"})
        return perms

    # ------------------------------------------------------------------ soumissions
    def count_submissions(self, uid: str, query: Optional[dict] = None) -> int:
        params = {"format": "json", "limit": 1}
        if query:
            params["query"] = json.dumps(query)
        page = self.get_json(f"/api/v2/assets/{quote(uid, safe='')}/data/", params)
        return int(page.get("count") or 0)

    def iter_submissions(self, uid: str, query: Optional[dict] = None,
                         fields: Optional[List[str]] = None, page_size: int = 300,
                         max_items: Optional[int] = None) -> Iterator[dict]:
        """Soumissions triées par ``_id`` croissant. ``page_size`` reste modeste : 1000
        provoque des 502 sur les gros formulaires (constaté sur kf.kobotoolbox.org)."""
        params = {"format": "json", "sort": json.dumps({"_id": 1})}
        if query:
            params["query"] = json.dumps(query)
        if fields:
            params["fields"] = json.dumps(fields)
        yield from self.paginate(f"/api/v2/assets/{quote(uid, safe='')}/data/", params,
                                 min(page_size, 1000), max_items)

    def submit(self, id_string: str, submission: dict, owner: Optional[str] = None) -> dict:
        """Crée une soumission dans un formulaire déployé (API OpenRosa JSON).

        Renvoie ``{"status": "created"|"duplicate", "instanceID": ...}``. Un 202 signifie
        que la même soumission est déjà sur le serveur (reprise après interruption) ;
        un 409 signale un instanceID réutilisé avec un autre contenu."""
        payload = {"id": id_string, "submission": submission}
        path = f"/{quote(owner, safe='')}/submission" if owner else "/submission"
        resp = self.request("POST", path, base=self.kc_url, json_body=payload,
                            ok=(200, 201, 202), params={"format": "json"},
                            headers={"X-OpenRosa-Version": "1.0"})
        try:
            body = resp.json()
        except ValueError:
            body = {}
        status = "duplicate" if resp.status_code == 202 else "created"
        instance = (body.get("instanceID") if isinstance(body, dict) else None) or \
            (submission.get("meta") or {}).get("instanceID")
        return {"status": status, "instanceID": instance, "http": resp.status_code,
                "message": body.get("message") if isinstance(body, dict) else ""}

    def bulk_update(self, uid: str, submission_ids: List[int], data: Dict[str, str]) -> dict:
        """Modifie les mêmes champs sur une liste de soumissions (chemins XML complets,
        ex. ``groupe/question``). Les valeurs sont envoyées sous forme de texte."""
        body = {"payload": {"submission_ids": [int(i) for i in submission_ids],
                            "data": {k: ("" if v is None else str(v)) for k, v in data.items()}}}
        resp = self.request("PATCH", f"/api/v2/assets/{quote(uid, safe='')}/data/bulk/",
                            json_body=body, ok=(200,), retry=False)
        try:
            return resp.json()
        except ValueError:
            return {}

    def download(self, url: str, dest_path: str, chunk: int = 65536) -> str:
        """Télécharge une pièce jointe (lien fourni dans ``_attachments``)."""
        resp = self.session.get(self._url(url), timeout=self.timeout, stream=True)
        if resp.status_code != 200:
            raise KoboError(E.code_for_status(resp.status_code), self._safe(_short_body(resp)),
                            resp.status_code)
        with open(dest_path, "wb") as fh:
            for part in resp.iter_content(chunk):
                if self.cancelled():
                    raise KoboError(E.CANCELLED)
                fh.write(part)
        return dest_path


def _short_body(resp, limit: int = 400) -> str:
    try:
        text = resp.text or ""
    except Exception:  # pragma: no cover
        text = ""
    text = " ".join(text.split())
    return text[:limit]
