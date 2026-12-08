"""Doubles de test : session HTTP simulée et formulaire fictif (aucune donnée réelle)."""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

TOKEN = "0123456789abcdef0123456789abcdef01234567"


class FakeResponse:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else (json.dumps(body) if body is not None else "")

    def json(self):
        if self._body is None:
            raise ValueError("pas de JSON")
        return self._body

    def iter_content(self, n):
        yield self.text.encode()


class FakeSession:
    """Répond selon une table (méthode, URL) -> liste de réponses (consommées dans l'ordre,
    la dernière est répétée). Enregistre chaque appel."""

    def __init__(self, routes=None):
        self.headers = {}
        self.routes = routes or {}
        self.calls = []

    def add(self, method, url, *responses):
        self.routes.setdefault((method, url), []).extend(responses)

    def request(self, method, url, params=None, json=None, timeout=None, headers=None):
        self.calls.append({"method": method, "url": url, "params": params, "json": json, "headers": headers})
        key = (method, url.split("?")[0])
        lst = self.routes.get(key)
        if not lst:
            return FakeResponse(404, {"detail": "Not found."})
        r = lst[0] if len(lst) == 1 else lst.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, timeout=None, stream=False):
        return self.request("GET", url)


def form_asset(uid="aTEST000000000000000001"):
    """Formulaire fictif : groupe, choix, géopoint, contrainte, répétition."""
    survey = [
        {"type": "start", "name": "start", "$xpath": "start"},
        {"type": "text", "name": "nom_site", "label": ["Nom du site", "Site name"], "required": True, "$xpath": "nom_site"},
        {"type": "begin_group", "name": "infos", "label": ["Infos"], "$xpath": "infos"},
        {"type": "integer", "name": "menages", "label": ["Nombre de ménages", "Households"], "required": True,
         "constraint": ". >= 0 and . <= 5000", "constraint_message": ["Entre 0 et 5000"], "$xpath": "infos/menages"},
        {"type": "decimal", "name": "surface_ha", "label": ["Surface (ha)", "Area (ha)"], "$xpath": "infos/surface_ha"},
        {"type": "select_one", "select_from_list_name": "statut", "name": "statut", "label": ["Statut", "Status"],
         "$xpath": "infos/statut"},
        {"type": "select_multiple", "select_from_list_name": "services", "name": "services", "label": ["Services"],
         "$xpath": "infos/services"},
        {"type": "date", "name": "date_visite", "label": ["Date de visite"], "$xpath": "infos/date_visite"},
        {"type": "end_group", "$kuid": "x"},
        {"type": "geopoint", "name": "position", "label": ["Position GPS"], "required": True, "$xpath": "position"},
        {"type": "text", "name": "code", "label": ["Code"], "constraint": "regex(., '^[A-Z]{2}[0-9]{3}$')",
         "$xpath": "code"},
        {"type": "begin_repeat", "name": "membres", "label": ["Membres"], "$xpath": "membres"},
        {"type": "text", "name": "prenom", "label": ["Prénom"], "$xpath": "membres/prenom"},
        {"type": "end_repeat"},
        {"type": "note", "name": "fin", "label": ["Merci"], "$xpath": "fin"},
    ]
    choices = [
        {"list_name": "statut", "name": "actif", "label": ["Actif", "Active"]},
        {"list_name": "statut", "name": "inactif", "label": ["Inactif", "Inactive"]},
        {"list_name": "services", "name": "eau", "label": ["Eau", "Water"]},
        {"list_name": "services", "name": "sante", "label": ["Santé", "Health"]},
        {"list_name": "services", "name": "ecole", "label": ["École", "School"]},
    ]
    return {"uid": uid, "name": "Formulaire de test", "owner__username": "testeur", "has_deployment": True,
            "deployment__active": True, "deployment__submission_count": 2, "deployed_version_id": "vTEST1",
            "deployment__uuid": "0123456789abcdef0123456789abcdef",
            # comme sur KoboToolbox : le XForm déployé porte l'uid de l'asset, pas le form_id
            "deployment__data_download_links": {"csv_legacy": f"https://kc.example.org/testeur/exports/{uid}/csv/"},
            "permissions": [{"user": "https://kf.example.org/api/v2/users/testeur/",
                             "permission": "https://kf.example.org/api/v2/permissions/add_submissions/"}],
            "content": {"survey": survey, "choices": choices,
                        "settings": {"id_string": "test_form", "default_language": "Français (fr)"},
                        "translations": ["Français (fr)", "English (en)"]}}


def submissions():
    return [
        {"_id": 101, "_uuid": "11111111-1111-1111-1111-111111111111", "nom_site": "Site A",
         "infos/menages": "12", "infos/surface_ha": "3.5", "infos/statut": "actif",
         "infos/services": "eau sante", "infos/date_visite": "2026-11-02", "position": "12.65 -8.0 350 5",
         "code": "AB123", "membres": [{"membres/prenom": "X"}], "__version__": "vTEST1",
         "meta/instanceID": "uuid:11111111-1111-1111-1111-111111111111",
         "_submission_time": "2026-11-02T10:00:00", "_submitted_by": "testeur",
         "_validation_status": {}, "_attachments": []},
        {"_id": 102, "_uuid": "22222222-2222-2222-2222-222222222222", "nom_site": "Site B",
         "infos/menages": "40", "infos/statut": "inactif", "position": "13.0 -7.5 0 0",
         "_submission_time": "2026-11-03T11:30:00+00:00", "_submitted_by": "testeur",
         "_validation_status": {"uid": "validation_status_approved", "label": "Approved"}, "_attachments": []},
    ]
