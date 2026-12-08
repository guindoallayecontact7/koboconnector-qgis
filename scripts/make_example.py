"""Génère le formulaire XLSForm d'exemple et la couche de test (données fictives).

Usage (Python de QGIS) :
    python-qgis-ltr.bat scripts\\make_example.py
Sortie : examples\\koboconnector_test_form.xlsx et examples\\sites_test.gpkg
"""
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Font

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "examples")
os.makedirs(OUT, exist_ok=True)

SURVEY = [
    ("type", "name", "label::Français (fr)", "label::English (en)", "required", "constraint",
     "constraint_message::Français (fr)", "constraint_message::English (en)"),
    ("start", "start", "", "", "", "", "", ""),
    ("end", "end", "", "", "", "", "", ""),
    ("text", "nom_site", "Nom du site", "Site name", "yes", "", "", ""),
    ("integer", "menages", "Nombre de ménages", "Number of households", "yes", ". >= 0 and . <= 5000",
     "Entre 0 et 5000", "Between 0 and 5000"),
    ("decimal", "surface_ha", "Surface (ha)", "Area (ha)", "", ". > 0", "Doit être positive", "Must be positive"),
    ("select_one statut", "statut", "Statut", "Status", "yes", "", "", ""),
    ("select_multiple services", "services", "Services présents", "Available services", "", "", "", ""),
    ("date", "date_visite", "Date de visite", "Visit date", "", ". <= today()", "Pas dans le futur",
     "Not in the future"),
    ("begin_group", "contact", "Contact", "Contact", "", "", "", ""),
    ("text", "responsable", "Responsable", "Person in charge", "", "", "", ""),
    ("text", "telephone", "Téléphone", "Phone", "", "regex(., '^[0-9 +]{8,15}$')", "Numéro invalide",
     "Invalid number"),
    ("end_group", "", "", "", "", "", "", ""),
    ("geopoint", "position", "Position GPS", "GPS location", "yes", "", "", ""),
    ("text", "code", "Code interne", "Internal code", "", "", "", ""),
]
CHOICES = [
    ("list_name", "name", "label::Français (fr)", "label::English (en)"),
    ("statut", "actif", "Actif", "Active"),
    ("statut", "inactif", "Inactif", "Inactive"),
    ("services", "eau", "Eau", "Water"),
    ("services", "ecole", "École", "School"),
    ("services", "sante", "Centre de santé", "Health centre"),
    ("services", "marche", "Marché", "Market"),
]
SETTINGS = [("form_title", "form_id", "version", "default_language"),
            ("KoboConnector - formulaire de test", "koboconnector_test", "2026120801", "Français (fr)")]


def write_form(path):
    wb = Workbook()
    for title, rows in (("survey", SURVEY), ("choices", CHOICES), ("settings", SETTINGS)):
        ws = wb.active if title == "survey" else wb.create_sheet(title)
        ws.title = title
        for r in rows:
            ws.append(list(r))
        for c in ws[1]:
            c.font = Font(bold=True)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 2))
    wb.save(path)


# 12 sites fictifs ; les lignes 4, 6, 9 et 12 contiennent des erreurs volontaires pour l'étape de validation
SITES = [
    # nom, ménages, surface, statut, services, date, responsable, téléphone, code, lon, lat
    ("Site A", 120, 3.5, "actif", "eau ecole", "2026-11-02", "Responsable 1", "00000001", "A-01", -8.00, 12.65),
    ("Site B", 85, 1.2, "inactif", "eau", "2026-11-03", "Responsable 2", "00000002", "B-02", -7.98, 12.62),
    ("Site C", 240, 6.0, "actif", "eau sante marche", "2026-11-04", "", "", "C-03", -8.03, 12.60),
    ("", 60, 0.8, "actif", "", "2026-11-05", "Responsable 4", "00000004", "D-04", -7.95, 12.66),       # nom manquant
    ("Site E", 310, 4.4, "Actif", "ecole", "2026-11-06", "Responsable 5", "00000005", "E-05", -8.06, 12.68),
    ("Site F", 9000, 2.0, "actif", "eau", "2026-11-07", "Responsable 6", "00000006", "F-06", -7.92, 12.59),  # > 5000
    ("Site G", 45, 0.5, "inactif", "marche", "2026-11-08", "Responsable 7", "", "G-07", -8.10, 12.63),
    ("Site H", 150, 2.7, "actif", "sante", "2026-11-09", "Responsable 8", "00000008", "H-08", -7.99, 12.70),
    ("Site I", 75, 1.1, "ferme", "eau", "2026-11-10", "Responsable 9", "00000009", "I-09", -8.02, 12.57),   # choix inconnu
    ("Site J", 200, 3.9, "actif", "eau ecole sante", "2026-11-11", "Responsable 10", "00000010", "J-10", -7.94, 12.64),
    ("Site K", 30, 0.3, "inactif", "", "2026-11-12", "", "", "K-11", -8.07, 12.61),
    ("Site L", 95, -1.0, "actif", "eau", "2026-11-13", "Responsable 12", "abc", "L-12", -8.01, 12.67),   # surface < 0, tél.
]


def write_layer(path):
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransformContext,
                           QgsFeature, QgsField, QgsFields, QgsGeometry, QgsPointXY, QgsVectorFileWriter,
                           QgsWkbTypes)
    from qgis.PyQt.QtCore import QDate, QVariant

    app = QgsApplication([], False)
    app.initQgis()
    fields = QgsFields()
    for name, typ in (("nom_site", QVariant.String), ("nb_menages", QVariant.Int), ("surface", QVariant.Double),
                      ("statut", QVariant.String), ("services", QVariant.String), ("date_visite", QVariant.Date),
                      ("responsable", QVariant.String), ("tel", QVariant.String), ("code_site", QVariant.String)):
        fields.append(QgsField(name, typ))
    if os.path.exists(path):
        os.remove(path)
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = "sites_test"
    w = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.Point, QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsCoordinateTransformContext(), opts)
    for s in SITES:
        f = QgsFeature(fields)
        f.setAttributes([s[0], s[1], s[2], s[3], s[4], QDate.fromString(s[5], "yyyy-MM-dd"), s[6], s[7], s[8]])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(s[9], s[10])))
        w.addFeature(f)
    del w
    app.exitQgis()


if __name__ == "__main__":
    write_form(os.path.join(OUT, "koboconnector_test_form.xlsx"))
    print("formulaire :", os.path.join(OUT, "koboconnector_test_form.xlsx"))
    if "--no-layer" not in sys.argv:
        write_layer(os.path.join(OUT, "sites_test.gpkg"))
        print("couche :", os.path.join(OUT, "sites_test.gpkg"))
