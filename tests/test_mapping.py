import os
import tempfile
import unittest

from fakes import form_asset

from koboconnector.core import mapping_engine as M
from koboconnector.core.asset_manager import AssetSummary, parse_form
from koboconnector.core.mapping_engine import LayerField, Mapping


class FormParsingTests(unittest.TestCase):
    def test_deployed_id_falls_back_to_uid(self):
        a = form_asset("aOTHER")
        a.pop("deployment__data_download_links")
        self.assertEqual(parse_form(a).id_string, "aOTHER")

    def test_structure(self):
        f = parse_form(form_asset())
        # L'envoi OpenRosa attend l'id du XForm déployé (l'uid de l'asset), pas le form_id XLSForm.
        self.assertEqual(f.id_string, "aTEST000000000000000001")
        self.assertEqual(f.formhub_uuid, "0123456789abcdef0123456789abcdef")
        self.assertEqual(f.version, "vTEST1")
        q = f.by_xpath()
        self.assertEqual(q["infos/menages"].label, "Nombre de ménages")
        self.assertTrue(q["infos/menages"].required)
        self.assertEqual(q["infos/statut"].choice_names(), ["actif", "inactif"])
        self.assertTrue(q["membres/prenom"].in_repeat)
        self.assertFalse(q["membres/prenom"].exportable)
        self.assertNotIn("fin", [x.xpath for x in f.exportable()])
        self.assertEqual([g.xpath for g in f.geo_questions()], ["position"])

    def test_english_labels(self):
        f = parse_form(form_asset(), "English (en)")
        self.assertEqual(f.by_xpath()["infos/menages"].label, "Households")

    def test_summary_search(self):
        s = AssetSummary.from_api(form_asset())
        self.assertTrue(s.matches("test"))
        self.assertTrue(s.matches("aTEST"))
        self.assertFalse(s.matches("zzz"))


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.form = parse_form(form_asset())

    def test_exact_and_geometry(self):
        fields = [LayerField("nom_site", "text"), LayerField("MENAGES", "integer"),
                  LayerField("surface_ha", "decimal"), LayerField("date_visite", "date")]
        m = Mapping(self.form, fields, "point").auto_map()
        e = m.entries
        self.assertEqual((e["nom_site"].value, e["nom_site"].status), ("nom_site", M.OK))
        self.assertEqual(e["infos/menages"].value, "MENAGES")
        self.assertEqual(e["position"].source, M.SRC_GEOMETRY)
        self.assertEqual(e["position"].status, M.OK)
        self.assertEqual(m.blocking(), [])

    def test_ambiguity_is_not_filled(self):
        fields = [LayerField("code_a", "text"), LayerField("code_b", "text")]
        m = Mapping(self.form, fields, "none").auto_map()
        self.assertEqual(m.entries["code"].status, M.AMBIGUOUS)
        self.assertEqual(m.entries["code"].source, M.SRC_NONE)
        self.assertEqual(set(m.entries["code"].candidates), {"code_a", "code_b"})
        self.assertIn("code", m.blocking())

    def test_label_similarity_needs_confirmation(self):
        fields = [LayerField("nb_menage", "integer")]
        m = Mapping(self.form, fields, "none").auto_map()
        e = m.entries["infos/menages"]
        self.assertEqual(e.value, "nb_menage")
        self.assertEqual(e.status, M.TO_CONFIRM)
        m.confirm("infos/menages")
        self.assertEqual(m.entries["infos/menages"].status, M.OK)

    def test_type_checks(self):
        fields = [LayerField("menages", "date"), LayerField("surface_ha", "text")]
        m = Mapping(self.form, fields, "none").auto_map()
        self.assertEqual(m.entries["infos/menages"].source, M.SRC_NONE)  # date -> entier refusé
        self.assertEqual(m.entries["infos/surface_ha"].status, M.TYPE_WARNING)
        m.set_field("infos/menages", "menages")
        self.assertEqual(m.entries["infos/menages"].status, M.INCOMPATIBLE)

    def test_polygon_gives_centroid_for_geopoint(self):
        m = Mapping(self.form, [], "polygon").auto_map()
        self.assertEqual(m.entries["position"].source, M.SRC_CENTROID)
        self.assertEqual(m.entries["position"].status, M.TO_CONFIRM)

    def test_required_missing(self):
        m = Mapping(self.form, [], "none").auto_map()
        self.assertIn("nom_site", m.problems().get(M.REQUIRED_MISSING, []))

    def test_template_roundtrip(self):
        fields = [LayerField("nom_site", "text"), LayerField("men", "integer")]
        m = Mapping(self.form, fields, "point").auto_map()
        m.set_field("infos/menages", "men")
        m.set_constant("infos/statut", "actif")
        path = os.path.join(tempfile.mkdtemp(), "modele.json")
        M.save_template(path, m, "couche")
        m2 = Mapping(self.form, fields, "point")
        skipped = m2.apply_template(M.load_template(path))
        self.assertEqual(skipped, [])
        self.assertEqual(m2.entries["infos/menages"].value, "men")
        self.assertEqual(m2.entries["infos/statut"].source, M.SRC_CONSTANT)
        self.assertEqual(m2.entries["position"].source, M.SRC_GEOMETRY)


if __name__ == "__main__":
    unittest.main()
