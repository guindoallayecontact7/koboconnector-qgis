import datetime as dt
import unittest

from fakes import form_asset

from koboconnector.core import constraints
from koboconnector.core.asset_manager import parse_form
from koboconnector.core.mapping_engine import LayerField, Mapping
from koboconnector.core.validation import (ERROR, WARNING, FeatureRecord, GeometryInfo, build_submission,
                                           validate)
from koboconnector.utils import converters as C


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.q = parse_form(form_asset()).by_xpath()

    def test_numbers(self):
        self.assertEqual(C.convert_value(self.q["infos/menages"], 12.0), "12")
        self.assertEqual(C.convert_value(self.q["infos/menages"], "12"), "12")
        with self.assertRaises(C.ConversionError):
            C.convert_value(self.q["infos/menages"], 12.5)
        self.assertEqual(C.convert_value(self.q["infos/surface_ha"], "3,25"), "3.25")
        self.assertIsNone(C.convert_value(self.q["infos/surface_ha"], None))
        self.assertIsNone(C.convert_value(self.q["infos/surface_ha"], "  "))

    def test_dates(self):
        self.assertEqual(C.convert_value(self.q["infos/date_visite"], dt.date(2026, 1, 5)), "2026-01-05")
        self.assertEqual(C.convert_value(self.q["infos/date_visite"], "05/01/2026"), "2026-01-05")
        with self.assertRaises(C.ConversionError):
            C.convert_value(self.q["infos/date_visite"], "hier")

    def test_choices(self):
        self.assertEqual(C.convert_value(self.q["infos/statut"], "Actif"), "actif")
        self.assertEqual(C.convert_value(self.q["infos/statut"], "INACTIF"), "inactif")
        with self.assertRaises(C.ConversionError):
            C.convert_value(self.q["infos/statut"], "ferme")
        self.assertEqual(C.convert_value(self.q["infos/services"], "Eau; Santé"), "eau sante")
        self.assertEqual(C.convert_value(self.q["infos/services"], "eau ecole"), "eau ecole")

    def test_geometry_strings(self):
        self.assertEqual(C.point_to_geopoint(-8.0, 12.65), "12.65 -8 0 0")
        self.assertEqual(C.ring_to_geoshape([(0, 0), (1, 0), (1, 1)]).count(";"), 3)
        with self.assertRaises(C.ConversionError):
            C.point_to_geopoint(500000, 1400000)  # coordonnées projetées oubliées
        self.assertEqual(C.parse_geo("12.65 -8.0 350 5")[0], (12.65, -8.0, 350.0, 5.0))


class ConstraintTests(unittest.TestCase):
    def test_supported(self):
        self.assertTrue(constraints.evaluate(". >= 0 and . <= 5000", "12"))
        self.assertFalse(constraints.evaluate(". >= 0 and . <= 5000", "6000"))
        self.assertTrue(constraints.evaluate("regex(., '^[A-Z]{2}[0-9]{3}$')", "AB123"))
        self.assertFalse(constraints.evaluate("regex(., '^[A-Z]{2}[0-9]{3}$')", "ab12"))
        self.assertTrue(constraints.evaluate("string-length(.) <= 5", "abc"))
        self.assertTrue(constraints.evaluate(". > ${menages}", "10", {"menages": "4"}))
        self.assertTrue(constraints.evaluate("not(selected(., 'eau'))", "sante"))
        self.assertTrue(constraints.evaluate(". <= today()", "2020-01-01"))

    def test_text_keeps_leading_zeros(self):
        # Une réponse numérique reste du texte : « 00000001 » ne doit pas devenir 1.
        self.assertTrue(constraints.evaluate("regex(., '^[0-9 +]{8,15}$')", "00000001"))
        self.assertTrue(constraints.evaluate("string-length(.) = 8", "00000001"))
        self.assertTrue(constraints.evaluate(". = 5", "5"))
        self.assertTrue(constraints.evaluate("${a} > ${b}", "x", {"a": "10", "b": "9"}))
        self.assertFalse(constraints.evaluate(". > 0", "-1"))

    def test_unsupported(self):
        with self.assertRaises(constraints.Unsupported):
            constraints.evaluate("jr:choice-name(., '${x}') != ''", "a")
        with self.assertRaises(constraints.Unsupported):
            constraints.evaluate(". > ${inconnue}", "1")


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.form = parse_form(form_asset())
        fields = [LayerField(n, f) for n, f in [("nom_site", "text"), ("menages", "integer"),
                                                ("statut", "text"), ("code", "text")]]
        self.mapping = Mapping(self.form, fields, "point").auto_map()

    def rec(self, fid, **attrs):
        g = GeometryInfo(kind="point", point=(-8.0, 12.65), centroid=(-8.0, 12.65), parts=1, empty=False)
        return FeatureRecord(fid, attrs, g)

    def test_report(self):
        recs = [self.rec(1, nom_site="A", menages=10, statut="actif", code="AB123"),
                self.rec(2, nom_site=None, menages=10, statut="actif", code="AB123"),        # obligatoire vide
                self.rec(3, nom_site="C", menages=9000, statut="actif", code="AB123"),       # contrainte
                self.rec(4, nom_site="D", menages=1, statut="ferme", code="AB123"),          # choix inconnu
                FeatureRecord(5, {"nom_site": "E", "menages": 2, "code": "AB123"}, GeometryInfo())]  # sans géométrie
        rep = validate(recs, self.mapping)
        self.assertEqual(rep.total, 5)
        self.assertEqual(rep.valid_count, 1)
        codes = {r.fid: {i.code for i in r.issues if i.level == ERROR} for r in rep.results}
        self.assertEqual(codes[2], {"required"})
        self.assertEqual(codes[3], {"constraint"})
        self.assertEqual(codes[4], {"unknown_choice"})
        self.assertEqual(codes[5], {"required"})
        self.assertEqual(rep.results[0].values["position"], "12.65 -8 0 0")
        self.assertTrue(rep.can_send())

    def test_ambiguous_mapping_blocks(self):
        m = Mapping(self.form, [LayerField("code_a", "text"), LayerField("code_b", "text")], "none").auto_map()
        rep = validate([FeatureRecord(1, {})], m)
        self.assertFalse(rep.can_send())

    def test_build_submission_formhub(self):
        sub = build_submission({"a": "1"}, "uuid:x", "v1", formhub_uuid="abc")
        self.assertEqual(sub["formhub"], {"uuid": "abc"})
        self.assertEqual(sub["__version__"], "v1")
        self.assertNotIn("formhub", build_submission({"a": "1"}, "uuid:x"))

    def test_build_submission_nests_groups(self):
        sub = build_submission({"nom_site": "A", "infos/menages": "3"}, "uuid:x", "v1")
        self.assertEqual(sub, {"nom_site": "A", "infos": {"menages": "3"}, "__version__": "v1",
                               "meta": {"instanceID": "uuid:x"}})


if __name__ == "__main__":
    unittest.main()
