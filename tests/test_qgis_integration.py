"""Tests d'intégration dans QGIS (sans interface) : couches, GeoPackage, synchronisation.

Lancement : ``run_tests.bat`` (utilise python-qgis-ltr.bat). Ignorés si QGIS est absent.
"""

import copy
import datetime as dt
import os
import tempfile
import unittest

from fakes import form_asset, submissions

try:
    from qgis.core import (QgsApplication, QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsProject,
                           QgsVectorLayer)
    from qgis.PyQt.QtCore import QDate
    HAVE_QGIS = True
except ImportError:  # pragma: no cover
    HAVE_QGIS = False

_APP = None


def setUpModule():
    global _APP
    if HAVE_QGIS and QgsApplication.instance() is None:
        _APP = QgsApplication([], False)
        _APP.initQgis()


class FakeClient:
    """Client Kobo simulé pour les opérations (aucun réseau)."""
    base = "https://kf.example.org"

    def __init__(self):
        self.subs = submissions()
        self.patches = []

    def get_asset(self, uid):
        return form_asset(uid)

    def count_submissions(self, uid, query=None):
        return len(self._filter(query))

    def _filter(self, query):
        subs = self.subs
        if query and "_id" in query and "$in" in query["_id"]:
            subs = [s for s in subs if s["_id"] in query["_id"]["$in"]]
        return subs

    def iter_submissions(self, uid, query=None, fields=None, page_size=300, max_items=None):
        for s in self._filter(query)[: max_items or None]:
            yield copy.deepcopy(s)

    def bulk_update(self, uid, ids, data):
        self.patches.append((ids, data))
        for s in self.subs:
            if s["_id"] in ids:
                for k, v in data.items():
                    s[k] = v
        return {"successes": len(ids)}


@unittest.skipUnless(HAVE_QGIS, "QGIS absent")
class LayerTests(unittest.TestCase):
    def make_layer(self, crs="EPSG:32630"):
        lyr = QgsVectorLayer(f"Point?crs={crs}&field=nom_site:string&field=menages:integer"
                             f"&field=date_visite:date", "sites", "memory")
        pr = lyr.dataProvider()
        feats = []
        for i, (x, y) in enumerate([(391000, 1398000), (392000, 1399000)]):
            f = QgsFeature(lyr.fields())
            f.setAttributes([f"S{i}", 10 + i, QDate(2026, 11, 1)])
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feats.append(f)
        self.assertTrue(pr.addFeatures(feats)[0])
        lyr.updateExtents()
        QgsProject.instance().addMapLayer(lyr)
        return lyr

    def test_describe_and_records_reprojected(self):
        from koboconnector.gis import layer_manager as L
        lyr = self.make_layer()
        info = L.describe(lyr)
        self.assertEqual(info.geom_kind, "point")
        self.assertEqual(info.crs, "EPSG:32630")
        self.assertEqual([f.family for f in info.fields], ["text", "integer", "date"])
        lyr.selectByIds([1])
        prep = L.prepare_source(lyr, L.MODE_SELECTED)
        recs = list(L.iter_records(prep))
        self.assertEqual(len(recs), 1)
        lon, lat = recs[0].geometry.point
        self.assertAlmostEqual(lat, 12.64, delta=0.05)   # UTM 30N -> Mali
        self.assertAlmostEqual(lon, -4.0, delta=0.1)
        prep = L.prepare_source(lyr, L.MODE_EXPRESSION, '"menages" > 10')
        self.assertEqual(len(list(L.iter_records(prep))), 1)
        self.assertIsNotNone(L.check_expression(lyr, '"menages" >'))

    def test_export_pipeline_dry_run(self):
        from koboconnector.core.asset_manager import parse_form
        from koboconnector.core.mapping_engine import Mapping
        from koboconnector.core.validation import validate
        from koboconnector.gis import layer_manager as L
        lyr = self.make_layer()
        form = parse_form(form_asset())
        m = Mapping(form, L.describe(lyr).fields, "point").auto_map()
        rep = validate(list(L.iter_records(L.prepare_source(lyr))), m)
        self.assertEqual(rep.valid_count, 2)
        self.assertEqual(rep.results[0].values["infos/date_visite"], "2026-11-01")
        self.assertTrue(rep.results[0].values["position"].startswith("12.6"))

    def test_polygon_centroid_and_line(self):
        from koboconnector.gis.layer_manager import geometry_info
        g = QgsGeometry.fromWkt("MULTIPOLYGON(((0 0,2 0,2 2,0 2,0 0),(0.5 0.5,1 0.5,1 1,0.5 0.5)),((5 5,6 5,6 6,5 5)))")
        info = geometry_info(g, None)
        self.assertEqual((info.kind, info.parts, info.holes), ("polygon", 2, 1))
        self.assertEqual(len(info.ring), 5)
        self.assertIsNotNone(info.centroid)
        info = geometry_info(QgsGeometry.fromWkt("CIRCULARSTRING(0 0, 1 1, 2 0)"), None)
        self.assertEqual(info.kind, "line")
        self.assertGreater(len(info.line), 3)


@unittest.skipUnless(HAVE_QGIS, "QGIS absent")
class ImportSyncTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "sortie.gpkg")
        self.client = FakeClient()

    def test_import_then_sync_cycle(self):
        from koboconnector import operations as O
        from koboconnector.core import synchronization as S
        from koboconnector.gis import gpkg_writer as G
        res = O.do_import(self.client, "aTEST", self.path, "test_form")
        self.assertEqual(res.count, 2)
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.featureCount(), 2)
        f = next(lyr.getFeatures())
        self.assertEqual(f["menages"], 12)
        self.assertEqual(f["date_visite"].toPyDate(), dt.date(2026, 11, 2))
        self.assertAlmostEqual(f.geometry().asPoint().y(), 12.65)
        self.assertEqual(G.load_meta(self.path, "test_form")["form_uid"], "aTEST")

        # 1. Rien n'a changé : tout est identique
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual(an.plan.unchanged, [101, 102], an.plan.counts())
        self.assertFalse(an.plan.has_changes)

        # 2. Nouvelle soumission + modification côté Kobo + modification locale
        new = copy.deepcopy(self.client.subs[1])
        new.update({"_id": 103, "_uuid": "33333333-3333-3333-3333-333333333333", "nom_site": "Site C"})
        self.client.subs.append(new)
        self.client.subs[0]["infos/menages"] = "15"
        lyr = G.open_layer(self.path, "test_form")
        fid102 = G.feature_index(lyr)[102]
        lyr.dataProvider().changeAttributeValues({fid102: {lyr.fields().indexFromName("menages"): 41}})
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual((an.plan.new, an.plan.remote_changed, an.plan.local_changed), ([103], [101], [102]))

        # 3. Application avec envoi des modifications locales
        actions = S.resolve(an.plan, push_local_changes=True)
        r = O.sync_apply(self.client, an, actions)
        self.assertEqual((r.inserted, r.updated, r.pushed), (1, 1, 1), r.errors)
        self.assertEqual(self.client.patches, [([102], {"infos/menages": "41"})])
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.featureCount(), 3)
        idx = G.feature_index(lyr)
        self.assertEqual(lyr.getFeature(idx[101])["menages"], 15)

        # 4. Après application : de nouveau tout identique
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.plan.has_changes, an.plan.counts())

        # 5. Conflit et suppression côté Kobo
        self.client.subs[0]["nom_site"] = "Distant"
        lyr.dataProvider().changeAttributeValues({idx[101]: {lyr.fields().indexFromName("nom_site"): "Local"}})
        self.client.subs = [s for s in self.client.subs if s["_id"] != 103]
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual((an.plan.conflicts, an.plan.deleted_remote), ([101], [103]))
        r = O.sync_apply(self.client, an, S.resolve(an.plan))
        self.assertEqual((r.flagged_deleted, r.kept), (1, 1))
        lyr = G.open_layer(self.path, "test_form")
        idx = G.feature_index(lyr)
        self.assertEqual(lyr.getFeature(idx[101])["nom_site"], "Local")          # rien d'écrasé
        self.assertEqual(lyr.getFeature(idx[101])["kc_sync_status"], "conflict")
        self.assertEqual(lyr.getFeature(idx[103])["kc_sync_status"], "deleted_remote")

    def test_geometry_edit_is_pushed(self):
        from koboconnector import operations as O
        from koboconnector.core import synchronization as S
        from koboconnector.gis import gpkg_writer as G
        O.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        fid = G.feature_index(lyr)[101]
        lyr.dataProvider().changeGeometryValues({fid: QgsGeometry.fromWkt("POINT(-8.5 12.7)")})
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual(an.plan.local_changed, [101])
        O.sync_apply(self.client, an, S.resolve(an.plan, push_local_changes=True))
        self.assertEqual(self.client.patches[-1], ([101], {"position": "12.7 -8.5 0 0"}))
        # Après l'envoi, la colonne texte GPS suit la nouvelle valeur et plus rien n'est en attente
        # (bug trouvé en test réel le 08/12/2026 : l'entité restait « modifiée dans QGIS »).
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.getFeature(fid)["position"], "12.7 -8.5 0 0")
        an = O.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.plan.has_changes, an.plan.counts())


if __name__ == "__main__":
    unittest.main()
