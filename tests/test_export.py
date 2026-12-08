import os
import tempfile
import unittest

from fakes import TOKEN, FakeResponse, FakeSession, form_asset

from koboconnector.core import errors as E
from koboconnector.core import export_engine as X
from koboconnector.core.api_client import KoboClient
from koboconnector.core.asset_manager import parse_form
from koboconnector.core.mapping_engine import LayerField, Mapping
from koboconnector.core.validation import FeatureRecord, GeometryInfo, validate

KC = "https://kc.example.org/testeur/submission"


def make_report(n=3):
    form = parse_form(form_asset())
    m = Mapping(form, [LayerField("nom_site", "text"), LayerField("menages", "integer")], "point").auto_map()
    g = GeometryInfo(kind="point", point=(-8.0, 12.6), centroid=(-8.0, 12.6), parts=1, empty=False)
    recs = [FeatureRecord(i, {"nom_site": f"S{i}", "menages": i}, g) for i in range(1, n + 1)]
    recs.append(FeatureRecord(99, {"nom_site": None, "menages": 1}, g))  # invalide
    return form, validate(recs, m)


def make_client(session):
    return KoboClient("https://kf.example.org", TOKEN, kc_url="https://kc.example.org", session=session,
                      sleep=lambda s: None, retries=0)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.form, self.report = make_report()

    def journal(self):
        return X.ExportJournal.create(self.dir, self.form.uid, self.form.id_string, self.form.version, "testeur",
                                      "couche", "memoire", [r.fid for r in self.report.results],
                                      formhub_uuid=self.form.formhub_uuid)

    def test_instance_ids_are_deterministic(self):
        self.assertEqual(X.instance_id_for("job", 1), X.instance_id_for("job", 1))
        self.assertNotEqual(X.instance_id_for("job", 1), X.instance_id_for("job", 2))

    def test_send_and_skip_invalid(self):
        s = FakeSession()
        s.add("POST", KC, FakeResponse(201, {"message": "ok"}))
        j = self.journal()
        res = X.run_export(make_client(s), self.report, j)
        self.assertEqual((res.sent, res.failed, res.skipped), (3, 0, 1))
        body = s.calls[0]["json"]
        self.assertEqual(body["id"], "aTEST000000000000000001")  # uid de l asset, comme le serveur réel
        self.assertEqual(body["submission"]["infos"]["menages"], "1")
        self.assertEqual(body["submission"]["position"], "12.6 -8 0 0")
        self.assertEqual(body["submission"]["__version__"], "vTEST1")
        self.assertEqual(body["submission"]["formhub"], {"uuid": "0123456789abcdef0123456789abcdef"})
        self.assertTrue(body["submission"]["meta"]["instanceID"].startswith("uuid:"))
        self.assertIsNotNone(X.ExportJournal.load(j.path).data["finished"])

    def test_resume_after_network_failure_without_duplicates(self):
        class ConnectionError_(Exception):
            pass
        s = FakeSession()
        s.add("POST", KC, FakeResponse(201, {}), ConnectionError_("coupure"))
        j = self.journal()
        res = X.run_export(make_client(s), self.report, j)
        self.assertEqual(res.stopped, E.NETWORK)
        self.assertEqual(res.sent, 1)
        first_ids = [c["json"]["submission"]["meta"]["instanceID"] for c in s.calls]
        # reprise : le serveur reconnaît la deuxième (déjà arrivée malgré la coupure) en doublon
        j2 = X.ExportJournal.load(j.path)
        self.assertEqual(len(j2.pending_fids()), 2)
        s2 = FakeSession()
        s2.add("POST", KC, FakeResponse(202, {"error": "Duplicate Instance"}), FakeResponse(201, {}))
        res2 = X.run_export(make_client(s2), self.report, j2)
        self.assertEqual((res2.duplicates, res2.sent), (1, 1))
        self.assertEqual(s2.calls[0]["json"]["submission"]["meta"]["instanceID"], first_ids[1])
        self.assertEqual(X.ExportJournal.unfinished(self.dir), [])

    def test_auth_error_stops_everything(self):
        s = FakeSession()
        s.add("POST", KC, FakeResponse(401, {"detail": "Invalid token."}))
        res = X.run_export(make_client(s), self.report, self.journal())
        self.assertEqual(res.stopped, E.AUTH)
        self.assertEqual(len(s.calls), 1)

    def test_bad_request_continues(self):
        s = FakeSession()
        s.add("POST", KC, FakeResponse(400, {"x": ["mauvais"]}), FakeResponse(201, {}))
        res = X.run_export(make_client(s), self.report, self.journal())
        self.assertEqual((res.failed, res.sent), (1, 2))

    def test_dry_run_sends_nothing(self):
        s = FakeSession()
        j = X.ExportJournal.create(self.dir, self.form.uid, "test_form", "v", "testeur", "c", "m",
                                   [r.fid for r in self.report.results], persist=False)
        res = X.run_export(make_client(s), self.report, j, dry_run=True)
        self.assertEqual(s.calls, [])
        self.assertEqual(res.sent, 3)
        self.assertEqual(len(res.payload_preview), 3)
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith(".json")], [])

    def test_cancel(self):
        s = FakeSession()
        s.add("POST", KC, FakeResponse(201, {}))
        res = X.run_export(make_client(s), self.report, self.journal(), cancelled=lambda: True)
        self.assertEqual(res.stopped, E.CANCELLED)
        self.assertEqual(s.calls, [])


if __name__ == "__main__":
    unittest.main()
