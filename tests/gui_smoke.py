"""Essai de l'interface sans QGIS Desktop : ouvre la fenêtre avec un profil temporaire, des
formulaires fictifs et une couche mémoire, parcourt toutes les pages et l'assistant d'envoi,
et enregistre des captures. Usage : python-qgis-ltr.bat gui_smoke.py <dossier_captures> [en]"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
LANG = sys.argv[2] if len(sys.argv) > 2 else "fr"
os.makedirs(OUT, exist_ok=True)
profile = tempfile.mkdtemp(prefix="kc_profile_")
app = QgsApplication([], True, profile)
app.initQgis()

from qgis.PyQt.QtCore import QDate  # noqa: E402
from qgis.PyQt.QtWidgets import QApplication  # noqa: E402

from fakes import form_asset  # noqa: E402
from koboconnector.utils.i18n import set_language  # noqa: E402

set_language(LANG)
from koboconnector.core.asset_manager import AssetSummary  # noqa: E402
from koboconnector.core.authentication import Account  # noqa: E402
from koboconnector.core.validation import validate  # noqa: E402
from koboconnector.gui.context import AppContext  # noqa: E402
from koboconnector.gui.main_dialog import MainDialog  # noqa: E402

lyr = QgsVectorLayer("Point?crs=EPSG:32630&field=nom_site:string&field=nb_menages:integer&field=statut:string"
                     "&field=code_a:string&field=code_b:string", "sites_enquete", "memory")
feats = []
for i in range(12):
    f = QgsFeature(lyr.fields())
    f.setAttributes([f"Site {i}" if i != 3 else None, 10 * i if i != 5 else 9000,
                     ["actif", "Inactif", "ferme"][i % 3], "AB123", "x"])
    f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(391000 + i * 500, 1398000 + i * 300)))
    feats.append(f)
lyr.dataProvider().addFeatures(feats)
QgsProject.instance().addMapLayer(lyr)

ctx = AppContext(None)
ctx.account = Account("x", "Compte de test", "global", "https://kf.kobotoolbox.org", "https://kc.kobotoolbox.org")
ctx.username = "testeur"
asset = form_asset()
ctx.forms = [AssetSummary.from_api(asset),
             AssetSummary.from_api({"uid": "aDRAFT", "name": "Brouillon enquête ménages", "has_deployment": False,
                                    "date_modified": "2026-12-01T10:00:00Z", "owner__username": "testeur"})]
ctx.asset_cache[asset["uid"]] = asset
ctx.history.add("import", account="Compte de test", form="Formulaire de test", layer="test_form",
                counts={"imported": 240}, duration_s=4.2)
ctx.history.add("export", account="Compte de test", form="Formulaire de test", layer="sites_enquete",
                counts={"selected": 12, "valid": 9, "invalid": 3, "sent": 9}, duration_s=6.8)

dlg = MainDialog(ctx)
dlg.show()


def shot(name):
    for _ in range(5):
        QApplication.processEvents()
    dlg.grab().save(os.path.join(OUT, f"{name}.png"))


for key in dlg.keys:
    dlg.open_page(key)
    shot(f"page_{key}")

# assistant d'envoi
w = dlg.pages["export"]
dlg.open_page("export", asset["uid"])
w.layer_combo.setLayer(lyr)
shot("export_1_layer")
w.next()
shot("export_2_form")
from koboconnector.core.asset_manager import parse_form  # noqa: E402
from koboconnector.core.mapping_engine import Mapping  # noqa: E402
from koboconnector.gis import layer_manager as L  # noqa: E402

w.asset = asset
w.form = parse_form(asset)
info = L.describe(lyr)
w.mapping = Mapping(w.form, info.fields, info.geom_kind).auto_map()
w.mapping_widget.set_mapping(w.mapping, lyr.name())
w.go(2)
shot("export_3_mapping")
w.mapping.set_field("code", "code_a")
w.mapping_widget.refresh()
w.report = validate(list(L.iter_records(L.prepare_source(lyr))), w.mapping)
w.go(3)
w._show_validation()
shot("export_4_validation")
w._show_preview()
w.go(4)
shot("export_5_preview")
w._show_confirm()
w.go(5)
shot("export_6_confirm")
print("OK", OUT, "valid", w.report.valid_count, "invalid", w.report.invalid_count)

# suivi de collecte : couche importée (client simulé), zone d'étude avec objectif
import copy  # noqa: E402
from koboconnector import operations as ops  # noqa: E402
from koboconnector.gis import gpkg_writer as G  # noqa: E402
from test_qgis_integration import FakeClient  # noqa: E402

client = FakeClient()
for i in range(3, 9):
    s = copy.deepcopy(client.subs[i % 2])
    s.update({"_id": 100 + i, "_uuid": f"{i:08d}-0000-0000-0000-000000000000",
              "_submitted_by": ["awa", "moussa", "testeur"][i % 3],
              "position": f"{12.6 + i * 0.01} {-8.0 + i * 0.01} 0 {[4, 8, 35][i % 3]}",
              "start": "2026-11-04T09:00:00", "end": f"2026-11-04T09:{[2, 15, 40][i % 3]:02d}:00"})
    client.subs.append(s)
gpkg = os.path.join(tempfile.mkdtemp(), "suivi.gpkg")
ops.do_import(client, "aTEST", gpkg, "enquete")
imported = G.open_layer(gpkg, "enquete")
QgsProject.instance().addMapLayer(imported)
zones = QgsVectorLayer("Polygon?crs=EPSG:4326&field=commune:string&field=objectif:integer", "communes", "memory")
for nom, obj, wkt in (("Nord", 6, "POLYGON((-8.1 12.62,-7.85 12.62,-7.85 12.75,-8.1 12.75,-8.1 12.62))"),
                      ("Sud", 10, "POLYGON((-8.1 12.5,-7.85 12.5,-7.85 12.62,-8.1 12.62,-8.1 12.5))")):
    zf = QgsFeature(zones.fields())
    zf.setAttributes([nom, obj])
    zf.setGeometry(QgsGeometry.fromWkt(wkt))
    zones.dataProvider().addFeatures([zf])
QgsProject.instance().addMapLayer(zones)
mp = dlg.pages["monitor"]
dlg.open_page("monitor")
mp.area_combo.setCurrentIndex(mp.area_combo.findData(zones.id()))
mp.zone_combo.setCurrentIndex(mp.zone_combo.findData(zones.id()))
mp.target_combo.setCurrentIndex(mp.target_combo.findData("objectif"))
mp.apply_style()
mp.run_qc()
shot("monitor_qc")
mp.run_coverage()
shot("monitor_coverage")
# rendu de la carte avec les couches produites, pour vérifier les styles
from qgis.core import QgsMapRendererParallelJob, QgsMapSettings, QgsRectangle  # noqa: E402
from qgis.PyQt.QtCore import QSize, Qt  # noqa: E402
by_name = {x.name(): x for x in QgsProject.instance().mapLayers().values()}
qc_l = next(x for n, x in by_name.items() if n.startswith("enquete (") and ("qualit" in n or "quality" in n))
cov_l = next(x for n, x in by_name.items() if n.startswith("enquete (") and x is not qc_l)
for label_, layers_ in (("map_points", [imported, zones]), ("map_qc", [qc_l, imported]), ("map_coverage", [imported, cov_l])):
    ms = QgsMapSettings()
    ms.setLayers(layers_)
    ms.setDestinationCrs(imported.crs())
    ms.setExtent(QgsRectangle(-8.12, 12.48, -7.83, 12.77))
    ms.setOutputSize(QSize(500, 500))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    job.renderedImage().save(os.path.join(OUT, f"{label_}.png"))
names = [x.name() for x in QgsProject.instance().mapLayers().values()]
print("SUIVI", mp.c_total.value_label.text() if hasattr(mp.c_total, "value_label") else "", names)

# publication : champs, grille, carte web, temps, PMTiles
pp = dlg.pages["publish"]
dlg.open_page("publish")
pp.layer_combo.setCurrentIndex(pp.layer_combo.findData(imported.id()))
pp.zones_combo.setCurrentIndex(pp.zones_combo.findData(cov_l.id()))
unchecked = [pp.fields.item(i).data(256) for i in range(pp.fields.count())
             if pp.fields.item(i).checkState() != Qt.CheckState.Checked]
shot("publish_page")
html_path = pp.export_html(os.path.join(OUT, "carte_publique.html"))
pp.enable_time()
shot("publish_done")
pm = pp.export_pmtiles(os.path.join(OUT, "publique.pmtiles"))
pp.mode_combo.setCurrentIndex(pp.mode_combo.findData("aggregate"))
pp.min_count.setValue(2)
pp.distance.setValue(5000)
pp.export_html(os.path.join(OUT, "carte_mailles.html"))
html = open(html_path, encoding="utf-8").read()
print("PUBLICATION", "decoches", unchecked, "html", len(html), "agents absents",
      all(a not in html for a in ("awa", "moussa", "testeur")),
      "temps", imported.temporalProperties().isActive(), "pmtiles", bool(pm) and os.path.getsize(pm))
# couche de contrôle qualité : pas de date, champ « agent » décoché
pp.layer_combo.setCurrentIndex(pp.layer_combo.findData(qc_l.id()))
qc_off = [pp.fields.item(i).data(256) for i in range(pp.fields.count())
          if pp.fields.item(i).checkState() != Qt.CheckState.Checked]
pp.enable_time()
print("QC_LAYER", qc_off, "bouton temps actif", pp.time_btn.isEnabled(), pp.banner.text()[:60])
dlg.close()
QgsProject.instance().removeAllMapLayers()
app.exitQgis()
