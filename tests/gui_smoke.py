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
dlg.close()
QgsProject.instance().removeAllMapLayers()
app.exitQgis()
