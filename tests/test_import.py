import datetime as dt
import unittest

from fakes import form_asset, submissions

from koboconnector.core import import_engine as I
from koboconnector.core.asset_manager import parse_form


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.form = parse_form(form_asset())

    def test_flatten(self):
        t = I.flatten(self.form, submissions())
        names = [c.name for c in t.columns]
        for n in ("kobo_id", "nom_site", "menages", "statut", "services", "position", "membres", "kc_hash"):
            self.assertIn(n, names)
        self.assertEqual(t.geom_kind, "point")
        r0, r1 = t.rows
        self.assertEqual(r0["kobo_id"], 101)
        self.assertEqual(r0["menages"], 12)
        self.assertEqual(r0["surface_ha"], 3.5)
        self.assertEqual(r0["date_visite"], dt.date(2026, 11, 2))
        self.assertEqual(r0["services"], "eau sante")
        self.assertIn("prenom", r0["membres"])
        self.assertEqual(r1["validation"], "Approved")
        self.assertEqual(r1["submitted_at"], dt.datetime(2026, 11, 3, 11, 30))
        self.assertEqual(t.wkts[0], "POINT (-8.00000000 12.65000000)")
        self.assertEqual(len(r0["kc_hash"]), 40)

    def test_labels_option(self):
        t = I.flatten(self.form, submissions(), I.ImportOptions(label_values=True))
        self.assertEqual(t.rows[0]["statut"], "Actif")
        self.assertEqual(t.rows[0]["services"], "Eau; Santé")

    def test_bad_values_are_counted_not_fatal(self):
        subs = submissions()
        subs[0]["infos/menages"] = "beaucoup"
        subs[1]["position"] = "pas un point"
        t = I.flatten(self.form, subs)
        self.assertIsNone(t.rows[0]["menages"])
        self.assertEqual(t.warnings.get("value_not_converted"), 1)
        self.assertEqual(t.warnings.get("geometry_unreadable"), 1)

    def test_unknown_keys_kept(self):
        subs = submissions()
        subs[0]["ancienne_question"] = "v"
        t = I.flatten(self.form, subs)
        self.assertIn("ancienne_question", [c.name for c in t.columns])

    def test_wkt_shapes(self):
        self.assertEqual(I.geometry_wkt("polygon", "0 0 0 0;0 1 0 0;1 1 0 0"),
                         "POLYGON ((0.00000000 0.00000000, 1.00000000 0.00000000, 1.00000000 1.00000000, "
                         "0.00000000 0.00000000))")
        self.assertTrue(I.geometry_wkt("line", "0 0;1 1").startswith("LINESTRING"))
        self.assertEqual(I.geometry_wkt("point", [12.5, -8.1]), "POINT (-8.10000000 12.50000000)")

    def test_query_builder(self):
        q = I.build_query("2026-11-01", "2026-11-30", min_id=100)
        self.assertEqual(q["_submission_time"], {"$gte": "2026-11-01T00:00:00", "$lte": "2026-11-30T23:59:59"})
        self.assertEqual(q["_id"], {"$gt": 100})
        self.assertIsNone(I.build_query())
        self.assertEqual(I.parse_id_list("12, 15-17 30"), [12, 15, 16, 17, 30])

    def test_local_hash_stable_across_types(self):
        cols = ["a", "b", "c"]
        h1 = I.local_hash({"a": 1.0, "b": dt.date(2026, 1, 2), "c": None}, cols, "POINT (1.000000001 2)")
        h2 = I.local_hash({"a": 1, "b": dt.date(2026, 1, 2), "c": ""}, cols, "POINT(1 2.0000000001)")
        self.assertEqual(h1, h2)


if __name__ == "__main__":
    unittest.main()
