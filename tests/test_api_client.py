import json
import unittest

from fakes import TOKEN, FakeResponse, FakeSession, form_asset

from koboconnector.core import errors as E
from koboconnector.core.api_client import KoboClient
from koboconnector.core.errors import KoboError
from koboconnector.core.servers import guess_kc_url, normalize_url

BASE = "https://kf.example.org"


def client(session, **kw):
    return KoboClient(BASE, TOKEN, session=session, sleep=lambda s: None, **kw)


class ServerTests(unittest.TestCase):
    def test_presets_and_guess(self):
        self.assertEqual(guess_kc_url("https://kf.kobotoolbox.org"), "https://kc.kobotoolbox.org")
        self.assertEqual(guess_kc_url("https://eu.kobotoolbox.org"), "https://kc-eu.kobotoolbox.org")
        self.assertEqual(guess_kc_url("https://kf.monserveur.org"), "https://kc.monserveur.org")

    def test_https_required(self):
        with self.assertRaises(KoboError) as ctx:
            normalize_url("http://kf.example.org")
        self.assertEqual(ctx.exception.code, E.INSECURE)
        self.assertEqual(normalize_url("kf.example.org/"), "https://kf.example.org")
        self.assertEqual(normalize_url("http://localhost:8000"), "http://localhost:8000")


class ClientTests(unittest.TestCase):
    def test_auth_header_and_me(self):
        s = FakeSession()
        s.add("GET", BASE + "/me/", FakeResponse(200, {"username": "testeur", "first_name": "T"}))
        s.add("GET", BASE + "/api/v2/assets/", FakeResponse(200, {"count": 3, "results": [], "next": None}))
        c = client(s)
        info = c.test_connection()
        self.assertEqual(s.headers["Authorization"], "Token " + TOKEN)
        self.assertEqual(info["username"], "testeur")
        self.assertEqual(info["form_count"], 3)

    def test_anonymous_profile_is_auth_error(self):
        s = FakeSession()
        s.add("GET", BASE + "/me/", FakeResponse(200, {"username": "AnonymousUser"}))
        with self.assertRaises(KoboError) as ctx:
            client(s).me()
        self.assertEqual(ctx.exception.code, E.AUTH)

    def test_401_message_never_contains_token(self):
        s = FakeSession()
        s.add("GET", BASE + "/me/", FakeResponse(401, text=f"Invalid token Token {TOKEN}"))
        with self.assertRaises(KoboError) as ctx:
            client(s).me()
        self.assertEqual(ctx.exception.code, E.AUTH)
        self.assertNotIn(TOKEN, str(ctx.exception.detail))

    def test_retry_on_502_then_success(self):
        s = FakeSession()
        s.add("GET", BASE + "/me/", FakeResponse(502, text="bad gateway"), FakeResponse(200, {"username": "u"}))
        self.assertEqual(client(s).me()["username"], "u")
        self.assertEqual(len(s.calls), 2)

    def test_network_error_after_retries(self):
        class Timeout(Exception):
            pass
        s = FakeSession()
        s.add("GET", BASE + "/me/", Timeout("lent"))
        with self.assertRaises(KoboError) as ctx:
            client(s, retries=2).me()
        self.assertEqual(ctx.exception.code, E.TIMEOUT)
        self.assertEqual(len(s.calls), 3)

    def test_pagination_follows_next(self):
        s = FakeSession()
        url = BASE + "/api/v2/assets/x/data/"
        s.add("GET", url, FakeResponse(200, {"count": 3, "next": url + "?start=2", "results": [{"_id": 1}, {"_id": 2}]}),
              FakeResponse(200, {"count": 3, "next": None, "results": [{"_id": 3}]}))
        ids = [r["_id"] for r in client(s).iter_submissions("x", query={"_id": {"$gt": 0}}, page_size=2)]
        self.assertEqual(ids, [1, 2, 3])
        first = s.calls[0]["params"]
        self.assertEqual(json.loads(first["query"]), {"_id": {"$gt": 0}})
        self.assertEqual(first["limit"], 2)
        self.assertIsNone(s.calls[1]["params"])  # l'URL suivante porte ses paramètres

    def test_submit_created_duplicate_conflict(self):
        s = FakeSession()
        kc = "https://kc.example.org/testeur/submission"
        s.add("POST", kc, FakeResponse(201, {"message": "Successful submission.", "instanceID": "uuid:a"}),
              FakeResponse(202, {"error": "Duplicate Instance"}),
              FakeResponse(409, {"error": "Submission with this instance ID already exists"}))
        c = client(s)
        sub = {"q": "1", "meta": {"instanceID": "uuid:a"}}
        self.assertEqual(c.submit("test_form", sub, owner="testeur")["status"], "created")
        self.assertEqual(s.calls[0]["json"], {"id": "test_form", "submission": sub})
        self.assertEqual(c.submit("test_form", sub, owner="testeur")["status"], "duplicate")
        with self.assertRaises(KoboError) as ctx:
            c.submit("test_form", sub, owner="testeur")
        self.assertEqual(ctx.exception.code, E.CONFLICT)

    def test_discover_kc_and_permissions(self):
        c = client(FakeSession())
        asset = form_asset()
        self.assertEqual(c.discover_kc_url(asset), "https://kc.example.org")
        self.assertIn("add_submissions", c.user_permissions(asset, "autre") | c.user_permissions(asset, "testeur"))
        self.assertNotIn("add_submissions", KoboClient.user_permissions({"permissions": []}, "autre"))

    def test_bulk_update_payload(self):
        s = FakeSession()
        s.add("PATCH", BASE + "/api/v2/assets/x/data/bulk/", FakeResponse(200, {"count": 1, "successes": 1}))
        client(s).bulk_update("x", [5], {"infos/menages": 7})
        self.assertEqual(s.calls[0]["json"], {"payload": {"submission_ids": [5], "data": {"infos/menages": "7"}}})

    def test_cancel(self):
        s = FakeSession()
        with self.assertRaises(KoboError) as ctx:
            client(s, cancelled=lambda: True).me()
        self.assertEqual(ctx.exception.code, E.CANCELLED)


if __name__ == "__main__":
    unittest.main()
