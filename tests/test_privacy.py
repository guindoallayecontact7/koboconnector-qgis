import json
import random
import re
import unittest

import fakes  # noqa: F401  (ajoute le dossier du plugin au chemin)
from koboconnector.core import privacy as P
from koboconnector.core import quality as Q
from koboconnector.core import webmap as W


class PrivacyTests(unittest.TestCase):
    def test_classify_fields(self):
        self.assertEqual(P.classify_field("nom_chef_menage"), P.R_PERSONAL)
        self.assertEqual(P.classify_field("Prénom"), P.R_PERSONAL)
        self.assertEqual(P.classify_field("telephoneRepondant"), P.R_PERSONAL)
        self.assertEqual(P.classify_field("submitted_by"), P.R_AGENT)
        self.assertEqual(P.classify_field("agent"), P.R_AGENT)            # couche de contrôle qualité
        self.assertEqual(P.classify_field("nom_enqueteur"), P.R_AGENT)
        self.assertEqual(P.classify_field("Enquêteur"), P.R_AGENT)
        self.assertEqual(P.classify_field("kc_hash"), P.R_TECHNICAL)
        self.assertEqual(P.classify_field("photo_maison", "image"), P.R_MEDIA)
        self.assertEqual(P.classify_field("position", "geopoint"), P.R_LOCATION)
        self.assertEqual(P.classify_field("gps_accuracy"), P.R_LOCATION)
        # champs ordinaires
        for name in ("village", "nombre_personnes", "type_toit", "kobo_id", "submitted_at", "canonical"):
            self.assertEqual(P.classify_field(name), "", name)

    def test_settings_validation(self):
        with self.assertRaises(ValueError):
            P.PrivacySettings(mode="flou")
        with self.assertRaises(ValueError):
            P.PrivacySettings(mode=P.MODE_GRID, distance_m=0)
        self.assertEqual(P.PrivacySettings(mode=P.MODE_EXACT, distance_m=0).min_count, 5)

    def test_grid_snaps_to_cell_center(self):
        a = P.snap_to_grid(-8.00010, 12.65010, 100)
        b = P.snap_to_grid(-8.00020, 12.65020, 100)     # même maille de 100 m
        self.assertEqual(a, b)
        # le centre de maille reste à moins d'une demi-diagonale (≈ 71 m) du point
        self.assertLess(Q.distance_m(-8.0001, 12.6501, *a), 72)

    def test_jitter_stays_in_ring(self):
        rng = random.Random(4)
        for _ in range(300):
            lon, lat = P.jitter(-8.0, 12.65, 500, rng)
            d = Q.distance_m(-8.0, 12.65, lon, lat)
            self.assertGreaterEqual(d, 99)       # jamais moins d'un cinquième
            self.assertLessEqual(d, 501)

    def test_protect_point_modes(self):
        exact = P.protect_point(-8.1234567, 12.7654321, P.PrivacySettings(mode=P.MODE_EXACT))
        self.assertEqual(exact, (-8.123457, 12.765432))
        grid = P.protect_point(-8.1234567, 12.7654321, P.PrivacySettings(mode=P.MODE_GRID, distance_m=1000))
        self.assertNotEqual(grid, exact)

    def test_aggregate_hides_small_cells(self):
        pts = [(-8.0 + i * 1e-5, 12.65) for i in range(6)] + [(-7.0, 13.0), (-7.00001, 13.0)]
        cells, dropped = P.aggregate(pts, 500, 3)
        self.assertEqual([c.count for c in cells], [6])
        self.assertEqual(dropped, 2)
        x0, y0, x1, y1 = cells[0].bounds
        self.assertTrue(x0 <= -8.0 <= x1 and y0 <= 12.65 <= y1)


class WebmapTests(unittest.TestCase):
    def test_daily_counts(self):
        self.assertEqual(W.daily_counts(["2026-12-02T10:00", "2026-12-01", None, "2026-12-02", ""]),
                         [("2026-12-01", 1, 1), ("2026-12-02", 2, 3)])

    def test_html_is_safe_and_complete(self):
        evil = "</script><script>alert(1)</script><!--"
        layers = [{"name": "Enquête", "kind": "points", "time": True, "legend": [["a", "#123456"]],
                   "features": [{"g": {"type": "Point", "coordinates": [-8.0, 12.65]},
                                 "p": [["village", evil]], "c": "#123456", "t": "2026-12-01"}]}]
        page = W.build_html("Titre <b>", layers, note="Positions sur une grille de 100 m.", generated="08/12/2026")
        self.assertIn(W.LEAFLET_JS_SRI, page)
        self.assertIn(W.LEAFLET_CSS_SRI, page)
        self.assertIn("Content-Security-Policy", page)
        self.assertIn("<title>Titre &lt;b&gt;</title>", page)
        self.assertNotIn(evil, page)                  # la valeur ne peut pas fermer la balise
        self.assertEqual(page.count("</script>"), 4)  # données, en-tête, Leaflet, code
        data = re.search(r'<script id="kc-data" type="application/json">(.*?)</script>', page, re.S).group(1)
        parsed = json.loads(data)                     # les < > & encodés restent du JSON valide
        self.assertEqual(parsed["layers"][0]["features"][0]["p"][0][1], evil)
        self.assertIn("08/12/2026", page)


if __name__ == "__main__":
    unittest.main()
