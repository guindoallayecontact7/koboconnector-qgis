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
    from qgis.core import (QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsProject,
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
        from koboconnector import operations as ops
        from koboconnector.core import synchronization as S
        from koboconnector.gis import gpkg_writer as G
        res = ops.do_import(self.client, "aTEST", self.path, "test_form")
        self.assertEqual(res.count, 2)
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.featureCount(), 2)
        f = next(lyr.getFeatures())
        self.assertEqual(f["menages"], 12)
        self.assertEqual(f["date_visite"].toPyDate(), dt.date(2026, 11, 2))
        self.assertAlmostEqual(f.geometry().asPoint().y(), 12.65)
        self.assertEqual(G.load_meta(self.path, "test_form")["form_uid"], "aTEST")

        # 1. Rien n'a changé : tout est identique
        an = ops.sync_analyze(self.client, self.path, "test_form")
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
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual((an.plan.new, an.plan.remote_changed, an.plan.local_changed), ([103], [101], [102]))

        # 3. Application avec envoi des modifications locales
        actions = S.resolve(an.plan, push_local_changes=True)
        r = ops.sync_apply(self.client, an, actions)
        self.assertEqual((r.inserted, r.updated, r.pushed), (1, 1, 1), r.errors)
        self.assertEqual(self.client.patches, [([102], {"infos/menages": "41"})])
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.featureCount(), 3)
        idx = G.feature_index(lyr)
        self.assertEqual(lyr.getFeature(idx[101])["menages"], 15)

        # 4. Après application : de nouveau tout identique
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.plan.has_changes, an.plan.counts())

        # 5. Conflit et suppression côté Kobo
        self.client.subs[0]["nom_site"] = "Distant"
        lyr.dataProvider().changeAttributeValues({idx[101]: {lyr.fields().indexFromName("nom_site"): "Local"}})
        self.client.subs = [s for s in self.client.subs if s["_id"] != 103]
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual((an.plan.conflicts, an.plan.deleted_remote), ([101], [103]))
        r = ops.sync_apply(self.client, an, S.resolve(an.plan))
        self.assertEqual((r.flagged_deleted, r.kept), (1, 1))
        lyr = G.open_layer(self.path, "test_form")
        idx = G.feature_index(lyr)
        self.assertEqual(lyr.getFeature(idx[101])["nom_site"], "Local")          # rien d'écrasé
        self.assertEqual(lyr.getFeature(idx[101])["kc_sync_status"], "conflict")
        self.assertEqual(lyr.getFeature(idx[103])["kc_sync_status"], "deleted_remote")

    def test_geometry_edit_is_pushed(self):
        from koboconnector import operations as ops
        from koboconnector.core import synchronization as S
        from koboconnector.gis import gpkg_writer as G
        ops.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        fid = G.feature_index(lyr)[101]
        lyr.dataProvider().changeGeometryValues({fid: QgsGeometry.fromWkt("POINT(-8.5 12.7)")})
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual(an.plan.local_changed, [101])
        ops.sync_apply(self.client, an, S.resolve(an.plan, push_local_changes=True))
        self.assertEqual(self.client.patches[-1], ([101], {"position": "12.7 -8.5 0 0"}))
        # Après l'envoi, la colonne texte GPS suit la nouvelle valeur et plus rien n'est en attente
        # (bug trouvé en test réel le 08/12/2026 : l'entité restait « modifiée dans QGIS »).
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.getFeature(fid)["position"], "12.7 -8.5 0 0")
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.plan.has_changes, an.plan.counts())

    def test_new_form_questions_become_columns(self):
        """Formulaire redéployé avec deux questions de plus : la synchronisation crée les
        colonnes, remplit les nouvelles soumissions et ne touche pas aux anciennes."""
        from koboconnector import operations as ops
        from koboconnector.core import synchronization as S
        from koboconnector.gis import gpkg_writer as G
        ops.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        avant = {f.id(): f.attributes() for f in lyr.getFeatures()}
        n_champs = lyr.fields().count()

        v2 = form_asset()
        survey = v2["content"]["survey"]
        pos = next(i for i, q in enumerate(survey) if q.get("name") == "code")
        survey[pos:pos] = [
            {"type": "text", "name": "telephone", "label": ["Téléphone"], "$xpath": "telephone"},
            {"type": "integer", "name": "nb_puits", "label": ["Nombre de puits"], "$xpath": "nb_puits"}]
        v2["deployed_version_id"] = "vTEST2"
        self.client.get_asset = lambda uid: v2

        # 1. Aucune soumission nouvelle : les colonnes manquantes sont quand même détectées
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.plan.has_changes, an.plan.counts())
        self.assertEqual(an.new_columns, ["telephone", "nb_puits"])
        self.assertTrue(an.has_work)
        r = ops.sync_apply(self.client, an, S.resolve(an.plan))
        self.assertEqual(r.added_fields, ["telephone", "nb_puits"], r.errors)
        lyr = G.open_layer(self.path, "test_form")
        self.assertEqual(lyr.fields().count(), n_champs + 2)
        self.assertGreaterEqual(lyr.fields().indexFromName("nb_puits"), 0)
        for f in lyr.getFeatures():     # anciennes valeurs intactes, nouvelles colonnes vides
            self.assertEqual(f.attributes()[:n_champs], avant[f.id()])
            for nom in ("telephone", "nb_puits"):
                v = f[nom]
                self.assertTrue(v is None or (hasattr(v, "isNull") and v.isNull()), (nom, v))

        # 2. Ensuite rien n'est en attente : les colonnes vides ne comptent pas comme une modification locale
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.has_work, (an.plan.counts(), an.new_columns))

        # 3. Une soumission faite avec la nouvelle version arrive avec ses réponses
        new = copy.deepcopy(self.client.subs[1])
        new.update({"_id": 104, "_uuid": "44444444-4444-4444-4444-444444444444", "telephone": "70000000",
                    "nb_puits": "3", "__version__": "vTEST2"})
        self.client.subs.append(new)
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertEqual((an.plan.new, an.new_columns), ([104], []))
        ops.sync_apply(self.client, an, S.resolve(an.plan))
        lyr = G.open_layer(self.path, "test_form")
        f = lyr.getFeature(G.feature_index(lyr)[104])
        self.assertEqual((f["telephone"], f["nb_puits"]), ("70000000", 3))
        an = ops.sync_analyze(self.client, self.path, "test_form")
        self.assertFalse(an.has_work, (an.plan.counts(), an.new_columns))

    def test_collection_monitoring(self):
        """Suivi de collecte : lecture de la couche, contrôle qualité, styles, couverture."""
        from koboconnector import operations as ops
        from koboconnector.core import quality as Q
        from koboconnector.gis import gpkg_writer as G
        from koboconnector.gis import monitoring as MO
        extra = copy.deepcopy(self.client.subs[0])     # même position que 101 et GPS imprécis
        extra.update({"_id": 103, "_uuid": "33333333-3333-3333-3333-333333333333", "_submitted_by": "agent2",
                      "position": "12.65 -8.0 350 45", "start": "2026-11-04T09:00:00",
                      "end": "2026-11-04T09:02:00"})
        self.client.subs.append(extra)
        ops.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        meta = G.load_meta(self.path, "test_form")
        recs = {r.kobo_id: r for r in MO.records_from_layer(lyr, meta)}
        self.assertEqual(sorted(recs), [101, 102, 103])
        self.assertEqual((recs[101].accuracy_m, recs[103].accuracy_m), (5.0, 45.0))
        self.assertAlmostEqual(recs[101].lat, 12.65)
        self.assertEqual(recs[103].duration_min, 2.0)
        self.assertIsNone(recs[101].duration_min)

        zone = QgsVectorLayer("Polygon?crs=EPSG:4326&field=nom:string&field=objectif:integer", "zones", "memory")
        z = QgsFeature(zone.fields())
        z.setAttributes(["Z1", 4])
        z.setGeometry(QgsGeometry.fromWkt("POLYGON((-8.2 12.5,-7.8 12.5,-7.8 12.8,-8.2 12.8,-8.2 12.5))"))
        zone.dataProvider().addFeatures([z])
        hors = MO.outside_ids(list(recs.values()), zone)
        self.assertEqual(hors, {102})
        rep = Q.check(list(recs.values()), Q.QcSettings(), hors)
        self.assertEqual(rep.issues[103], [Q.GPS_ACCURACY, Q.TOO_SHORT, Q.DUPLICATE])
        self.assertEqual(rep.issues[101], [Q.DUPLICATE])
        self.assertEqual(rep.issues[102], [Q.OUTSIDE])

        labels = {c: c.upper() for c in Q.ISSUES}
        qc = MO.qc_layer(list(recs.values()), rep, "qc", labels)
        self.assertEqual(qc.featureCount(), 3)
        f103 = next(f for f in qc.getFeatures() if f["kobo_id"] == 103)
        self.assertEqual((f103["probleme"], f103["nb_problemes"], f103["proche_de"]), ("GPS_ACCURACY", 3, "101"))
        self.assertEqual(len(qc.renderer().categories()), 3)

        self.assertEqual(MO.style_layer(lyr, MO.STYLE_AGENT), 2)          # testeur, agent2
        self.assertEqual(MO.style_layer(lyr, MO.STYLE_VALIDATION, "vide"), 2)  # Approved + vide
        self.assertEqual(MO.style_layer(lyr, MO.STYLE_DATE), 2)           # 02/11 et 03/11

        cov = MO.coverage_layer(lyr, zone, "couverture", "objectif")
        f = next(cov.getFeatures())
        self.assertEqual((f["nom"], f["kc_soumissions"], f["kc_objectif"], f["kc_taux_pct"]), ("Z1", 2, 4.0, 50.0))
        cov2 = MO.coverage_layer(lyr, zone, "couverture")
        taux = next(cov2.getFeatures())["kc_taux_pct"]
        self.assertTrue(taux is None or taux.isNull(), taux)
        self.assertEqual(cov2.renderer().classAttribute(), "kc_soumissions")

    def test_publication(self):
        """Publication : champs retirés, positions généralisées, carte web, temps, PMTiles."""
        import json
        import random
        import re

        from koboconnector import operations as ops
        from koboconnector.core import privacy as P
        from koboconnector.core import quality as Q
        from koboconnector.core import webmap as W
        from koboconnector.gis import gpkg_writer as G
        from koboconnector.gis import monitoring as MO
        from koboconnector.gis import publish as PU
        ops.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        meta = G.load_meta(self.path, "test_form")
        infos = {i.name: i for i in PU.field_infos(lyr, meta)}
        self.assertEqual(infos["submitted_by"].reason, P.R_AGENT)
        self.assertEqual(infos["kc_hash"].reason, P.R_TECHNICAL)
        self.assertEqual(infos["menages"].reason, "")
        self.assertTrue(infos["submitted_at"].is_date)
        exclude = {n for n, i in infos.items() if i.reason}

        # grille de 1 km : 101 (-8.0, 12.65) part au centre de sa maille
        s = P.PrivacySettings(exclude, P.MODE_GRID, 1000)
        pub = PU.public_layer(lyr, s, "public", random.Random(1))
        self.assertEqual((pub.kept, pub.dropped), (2, 0))
        names = [f.name() for f in pub.layer.fields()]
        self.assertIn("menages", names)
        self.assertNotIn("submitted_by", names)
        self.assertNotIn("kc_hash", names)
        f101 = next(f for f in pub.layer.getFeatures() if f["kobo_id"] == 101)
        p = f101.geometry().asPoint()
        self.assertGreater(Q.distance_m(-8.0, 12.65, p.x(), p.y()), 1)
        self.assertLess(Q.distance_m(-8.0, 12.65, p.x(), p.y()), 710)

        # agrégation : 2 soumissions éloignées, seuil 2 -> rien de publié
        agg = PU.public_layer(lyr, P.PrivacySettings(exclude, P.MODE_AGGREGATE, 1000, 2), "mailles")
        self.assertEqual((agg.kept, agg.dropped), (0, 2))
        agg1 = PU.public_layer(lyr, P.PrivacySettings(exclude, P.MODE_AGGREGATE, 1000, 1), "mailles")
        self.assertEqual([f.name() for f in agg1.layer.fields()], [PU.COUNT_FIELD])
        self.assertEqual(agg1.kept, 2)

        # carte web : style par agent sur la source, mais agent retiré -> couleur unique sans légende
        MO.style_layer(lyr, MO.STYLE_AGENT)
        wl = PU.webmap_layer(lyr, pub, s, "Enquête", "submitted_at")
        self.assertEqual(wl["legend"], [])
        self.assertEqual([f["t"] for f in wl["features"]], ["2026-11-02", "2026-11-03"])
        self.assertTrue(wl["time"])
        MO.style_layer(lyr, MO.STYLE_VALIDATION, "vide")            # champ gardé -> légende
        wl2 = PU.webmap_layer(lyr, pub, P.PrivacySettings(exclude - {"validation"}, P.MODE_GRID, 1000),
                              "Enquête", "")
        self.assertEqual(len(wl2["legend"]), 2)
        self.assertFalse(wl2["time"])
        page = W.build_html("Test", [wl], note="grille 1 km")
        data = json.loads(re.search(r'id="kc-data" type="application/json">(.*?)</script>', page, re.S).group(1))
        props = dict(data["layers"][0]["features"][0]["p"])
        self.assertNotIn("submitted_by", props)
        self.assertNotIn("testeur", page)                           # nom d'agent absent du fichier

        zone = QgsVectorLayer("Polygon?crs=EPSG:4326&field=nom:string", "zones", "memory")
        z = QgsFeature(zone.fields())
        z.setAttributes(["Z1"])
        z.setGeometry(QgsGeometry.fromWkt("POLYGON((-8.2 12.5,-7.8 12.5,-7.8 12.8,-8.2 12.8,-8.2 12.5))"))
        zone.dataProvider().addFeatures([z])
        zl = PU.zones_webmap_layer(zone, "Zones")
        self.assertEqual(zl["features"][0]["g"]["type"], "Polygon")

        # vue temporelle : champ date réel, puis champ texte
        self.assertTrue(PU.enable_temporal(lyr, "submitted_at"))
        tp = lyr.temporalProperties()
        self.assertTrue(tp.isActive())
        self.assertTrue(tp.accumulateFeatures())
        self.assertFalse(PU.enable_temporal(lyr, "absent"))
        PU.disable_temporal(lyr)
        self.assertFalse(lyr.temporalProperties().isActive())

        # PMTiles
        if PU.pmtiles_available():
            from osgeo import ogr
            out = os.path.join(self.dir, "public.pmtiles")
            PU.export_pmtiles(pub.layer, out, "enquete", 0, 10)
            ds = ogr.Open(out)
            self.assertIsNotNone(ds)
            self.assertEqual(ds.GetDriver().GetName(), "PMTiles")
            self.assertEqual(ds.GetLayer(0).GetName(), "enquete")
            ds = None

    @unittest.skipUnless(os.environ.get("KC_TEST_PG"), "KC_TEST_PG non défini (ex. host=... dbname=... user=...)")
    def test_postgis_export(self):
        """Export PostGIS sur une base de test : création, refus sans écrasement, écrasement."""
        from qgis.core import QgsDataSourceUri, QgsProviderRegistry

        from koboconnector import operations as ops
        from koboconnector.core import privacy as P
        from koboconnector.gis import gpkg_writer as G
        from koboconnector.gis import publish as PU
        ops.do_import(self.client, "aTEST", self.path, "test_form")
        lyr = G.open_layer(self.path, "test_form")
        pub = PU.public_layer(lyr, P.PrivacySettings({"submitted_by"}, P.MODE_GRID, 500), "public")
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        name = "kc_test_temporaire"
        uri = QgsDataSourceUri(os.environ["KC_TEST_PG"]).uri(False)
        md.saveConnection(md.createConnection(uri, {"saveUsername": True}), name)
        try:
            self.assertIn(name, PU.postgres_connections())
            conn = md.findConnection(name)
            if conn.tableExists("public", "kc_enquete"):
                conn.dropVectorTable("public", "kc_enquete")
            self.assertEqual(PU.export_postgis(pub.layer, name, "public", "kc_enquete"), 2)
            with self.assertRaises(PU.TableExists):
                PU.export_postgis(pub.layer, name, "public", "kc_enquete")
            self.assertEqual(PU.export_postgis(pub.layer, name, "public", "kc_enquete", overwrite=True), 2)
            back = QgsVectorLayer(conn.tableUri("public", "kc_enquete"), "back", "postgres")
            self.assertTrue(back.isValid())
            self.assertEqual(back.featureCount(), 2)
            self.assertEqual(back.fields().indexFromName("submitted_by"), -1)
            self.assertGreaterEqual(back.fields().indexFromName("menages"), 0)
            conn.dropVectorTable("public", "kc_enquete")
        finally:
            md.deleteConnection(name)


if __name__ == "__main__":
    unittest.main()
