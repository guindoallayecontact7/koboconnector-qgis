# KoboConnector : documentation technique

Version 1.2.1.

## 1. Organisation du code

```
koboconnector/
  __init__.py            classFactory, __version__
  plugin.py              KoboConnectorPlugin : barre d'outils, menu Internet, ouverture de la fenêtre
  metadata.txt
  operations.py          import, analyse et application de la synchronisation (orchestration)
  core/                  logique pure Python, testée sans QGIS
    errors.py            KoboError et codes d'erreur
    servers.py           serveurs prédéfinis, normalisation des URL, adresse KoboCAT
    security.py          masquage des jetons, magasins de secrets
    api_client.py        client HTTP KPI v2 + OpenRosa
    authentication.py    comptes enregistrés (AccountManager)
    asset_manager.py     lecture de la structure d'un formulaire (FormSchema)
    mapping_engine.py    correspondance champs ↔ questions
    constraints.py       évaluateur restreint des contraintes XLSForm
    validation.py        contrôle des entités, construction des soumissions
    export_engine.py     journal d'envoi et boucle d'envoi
    import_engine.py     aplatissement des soumissions en colonnes
    quality.py           contrôle qualité d'une collecte (sans QGIS)
    privacy.py           champs sensibles, généralisation des positions (sans QGIS)
    webmap.py            page HTML de la carte web (sans QGIS)
    synchronization.py   comparaison couche ↔ serveur
    history.py           historique, exports CSV et Excel
  gis/
    layer_manager.py     lecture des couches QGIS, reprojection WGS 84
    gpkg_writer.py       écriture GeoPackage, métadonnées de synchronisation
    monitoring.py        styles, couches de contrôle qualité et de couverture
    publish.py           couche publique, carte web, vue temporelle, PostGIS, PMTiles
  workers/tasks.py       exécution en tâche de fond (QgsTask)
  gui/                   fenêtre principale et pages
  utils/                 conversions, journal, traductions
  resources/icons/       icônes SVG
```

Le dossier `core/` n'importe ni QGIS ni Qt, sauf `QgsAuthSecretStore` qui importe QGIS à l'appel. Toute la logique métier y est testable avec un faux client HTTP.

## 2. API KoboToolbox utilisée

Toutes les requêtes portent l'en-tête `Authorization: Token <clé>`.

| Usage | Requête |
|---|---|
| test de connexion | `GET {kf}/me/` |
| liste des formulaires | `GET {kf}/api/v2/assets/?q=asset_type:survey&ordering=-date_modified` (pagination `next`) |
| structure d'un formulaire | `GET {kf}/api/v2/assets/{uid}/` (`content.survey`, `content.choices`, `content.settings`) |
| comptage | `GET {kf}/api/v2/assets/{uid}/data/?limit=1&query=…` (`count`) |
| lecture des soumissions | `GET {kf}/api/v2/assets/{uid}/data/?start=…&limit=…&sort={"_id":1}&query=…` |
| création d'une soumission | `POST {kc}/{propriétaire}/submission` avec `{"id": <id du XForm déployé>, "submission": {…}}` |
| modification de soumissions | `PATCH {kf}/api/v2/assets/{uid}/data/bulk/` avec `{"payload": {"submission_ids": […], "data": {…}}}` |
| pièces jointes | `GET` sur `download_url` de chaque élément de `_attachments` |

L'`id` attendu à l'envoi est celui du XForm déployé. Sur KoboToolbox, c'est l'uid de l'asset (`aXXXX…`), pas le `form_id` de l'XLSForm : un envoi avec le `form_id` reçoit 404 (constaté le 8 décembre 2026). `asset_manager.deployed_xform_id()` le lit dans `deployment__data_download_links` (`…/exports/<id>/…`), avec repli sur l'uid. La soumission porte aussi `__version__` (`deployed_version_id`) et `formhub/uuid` (`deployment__uuid`).

`{kf}` est le serveur KPI (`kf.kobotoolbox.org`, `eu.kobotoolbox.org`). `{kc}` est le serveur KoboCAT (`kc.kobotoolbox.org`, `kc-eu.kobotoolbox.org`). L'adresse KoboCAT est devinée depuis l'adresse KPI, puis corrigée à partir de `deployment__data_download_links` du formulaire.

Codes de réponse à l'envoi : 201 créée, 202 doublon exact (même `instanceID`, même contenu), 409 même `instanceID` avec un contenu différent, 400 soumission refusée, 401 clé refusée, 403 droit manquant, 404 formulaire inconnu.

Les erreurs 502, 503, 504 et les erreurs réseau sont retentées trois fois avec un délai croissant. La taille de page par défaut est 300 : à 1000, le serveur répond souvent 502 sur les gros formulaires.

## 3. Sécurité des jetons

- Avec « Mémoriser », le jeton est enregistré dans le gestionnaire d'authentification QGIS (`QgsAuthManager`). La configuration utilise la méthode `APIHeader` quand elle existe, sinon `Basic`. Seule la référence `authcfg` est gardée dans `QgsSettings`.
- Sans « Mémoriser », le jeton est gardé dans un magasin en mémoire, vidé à la fermeture de QGIS.
- `security.redact()` masque les motifs `Token xxx` et les chaînes hexadécimales de 40 caractères dans tous les messages écrits au journal et dans les erreurs.
- Les URL en `http://` sont refusées, sauf pour `localhost`.

## 4. Envoi (export)

1. `layer_manager.prepare_source()` crée, dans le fil principal, une source d'entités et une transformation vers EPSG:4326.
2. `mapping_engine.auto_map()` propose les correspondances. Seuils : 0,92 pour une correspondance sûre, 0,72 pour une proposition à confirmer. Si deux champs ont des scores séparés de moins de 0,06, la question est marquée ambiguë et rien n'est choisi.
3. `validation.validate()` convertit et contrôle chaque entité. Les contraintes passent par `constraints.evaluate()`. Une construction XPath non prise en charge lève `Unsupported` et la contrainte est marquée « non vérifiée ».
4. `validation.build_submission()` construit le JSON imbriqué (groupes), ajoute `__version__` et `meta/instanceID`.
5. `export_engine.run_export()` envoie les soumissions dans une `QgsTask`.

### Reprise sans doublon

L'`instanceID` de chaque soumission vaut `uuid:` + `uuid5(job_id, fid)`. Il ne dépend que de l'envoi et de l'entité. Le journal d'envoi (`<profil>/koboconnector/exports/<job>.json`) garde l'état de chaque entité et il est réécrit de façon atomique. À la reprise, les entités déjà marquées envoyées sont sautées. Si le journal n'a pas pu être écrit après un envoi réussi, le serveur répond 202 au renvoi : aucun doublon n'est créé.

Les erreurs bloquantes (clé refusée, droit manquant, formulaire introuvable ou non déployé, annulation) arrêtent l'envoi. Les autres erreurs sont comptées par entité et l'envoi continue.

## 5. Import

`operations.do_import()` lit la structure du formulaire, récupère les soumissions page par page (triées par `_id`), les aplatit (`import_engine.flatten()`), télécharge les pièces jointes si demandé, puis écrit la couche GeoPackage avec `QgsVectorFileWriter`.

Choix de géométrie : la première question GPS hors groupe répété, ou celle choisie par l'utilisateur. Les dates sont converties en `QDate`, `QTime` et `QDateTime` (UTC).

Filtres (`import_engine.build_query()`), traduits en requête Mongo pour le paramètre `query` :

- période : `_submission_time` avec `$gte` / `$lte` ;
- identifiants : `_id` avec `$in` ;
- après un identifiant : `_id` avec `$gt` (synchronisation automatique) ;
- statut de validation : `_validation_status.uid`.

## 6. Synchronisation

À l'import, deux empreintes sont calculées pour chaque soumission :

- `kc_hash` : SHA-1 de la soumission brute renvoyée par le serveur ;
- `kc_local_hash` : SHA-1 des valeurs non vides des colonnes de questions, triées par nom de colonne, normalisées, plus la géométrie en WKT arrondie à 7 décimales.

Les paramètres de l'import (formulaire, filtre, options, colonnes) sont enregistrés dans une table `kc_sync_meta` du GeoPackage.

`sync_analyze()` relit la structure actuelle du formulaire. Les colonnes qu'elle produit et que la couche n'a pas encore (`gpkg_writer.missing_columns`, comparaison sans casse) sont listées dans `SyncAnalysis.new_columns`. `sync_apply()` les crée avec `add_missing_fields()` avant d'écrire les entités, puis les ajoute à `hash_columns`. Comme `kc_local_hash` ne prend que les valeurs non vides, une colonne nouvelle et vide ne fait pas passer une entité en « modifiée dans QGIS ».

`synchronization.make_plan()` compare l'état distant et l'état local :

| distant | local | catégorie |
|---|---|---|
| absent localement | | nouvelle |
| `kc_hash` changé | `kc_local_hash` inchangé | modifiée sur Kobo |
| `kc_hash` inchangé | `kc_local_hash` changé | modifiée dans QGIS |
| changé | changé | conflit |
| absent du serveur | présent | supprimée sur Kobo |

`synchronization.resolve()` transforme les choix de l'utilisateur en actions. `operations.sync_apply()` les exécute : envoi des modifications locales par `PATCH …/data/bulk/` si l'utilisateur l'a demandé, relecture, mise à jour des entités, ajout des nouvelles, marquage des supprimées (`kc_sync_status = deleted_remote`), puis mise à jour des métadonnées.

La synchronisation automatique (`gui/sync_page.SyncScheduler`, un `QTimer`) n'exécute que l'ajout des nouvelles soumissions.

## 7. Tâches de fond

`workers/tasks.run_task()` enveloppe une fonction dans une `QgsTask`. Le client HTTP est créé dans le fil principal (le jeton est lu dans `QgsAuthManager`, qui n'est pas sûr entre fils), avec sa propre `requests.Session`. Son attribut `cancelled` pointe sur `task.isCanceled`, ce qui permet d'interrompre une pagination ou un envoi. Les sources d'entités QGIS sont préparées dans le fil principal et lues dans la tâche.

## 8. Données locales

Dans `<profil QGIS>/koboconnector/` :

- `history.jsonl` : une ligne JSON par opération ;
- `exports/` : journaux d'envoi ;
- `templates/` : modèles de correspondance (JSON).

Réglages dans `QgsSettings`, sous la clé `koboconnector/`.

## 9. Traductions

`utils/i18n.py` contient un dictionnaire de paires (français, anglais). La langue suit la locale de QGIS (`locale/userLocale`) ou le réglage du plugin.

## 10. Tests

| Fichier | Contenu |
|---|---|
| `tests/fakes.py` | faux client HTTP et formulaire de test (groupes, choix, géopoint, contrainte, groupe répété) |
| `test_api_client.py` | pagination, reprises, erreurs, masquage, envoi |
| `test_mapping.py` | correspondance automatique, ambiguïtés, modèles |
| `test_validation.py` | conversions, contraintes, construction des soumissions |
| `test_export.py` | journal, reprise, doublons, erreurs bloquantes |
| `test_import.py` | aplatissement, filtres, empreintes |
| `test_synchronization.py` | catégories, résolution des conflits |
| `test_authentication.py` | comptes, magasins de secrets |
| `test_qgis_integration.py` | reprojection, essai à blanc, cycle import/synchronisation complet sur GeoPackage |
| `gui_smoke.py` | ouverture de toutes les pages et captures d'écran (hors suite automatique) |

`run_tests.bat` lance la suite avec le Python de QGIS. Résultat au 8 décembre 2026 : 63 tests, tous réussis.

Tests réels faits en lecture seule sur KoboToolbox Global (compte de l'auteur) : connexion, liste de 16 formulaires, structure, comptage, filtre par statut de validation et par date, import complet paginé de 796 soumissions vers GeoPackage (796 identifiants uniques, toutes géolocalisées), analyse de synchronisation (796 inchangées). Le plugin a aussi été chargé, ouvert, parcouru et déchargé dans QGIS Desktop 3.44.15.

Tests d'écriture faits le 8 décembre 2026 sur un formulaire de test (`examples/koboconnector_test_form.xlsx`) déployé sur un compte de secours de l'auteur :

- envoi de 8 sites, interrompu après 4 puis repris ; renvoi forcé des 8 avec les mêmes `instanceID` : 8 réponses 202, aucun doublon ;
- assistant complet piloté par script : 3 entités sélectionnées, 3 soumissions créées, `instanceID` écrits dans la couche ;
- import, modification locale (valeur et position) envoyée par `PATCH …/data/bulk/`, modification distante appliquée, conflit résolu ; nouvelle analyse : 9 inchangées.

Pas encore testé en réel : le téléchargement des pièces jointes (aucun formulaire disponible n'en contient), les serveurs EU et personnalisés.

## Suivi de collecte

`core/quality.py` ne dépend pas de QGIS. `check()` reçoit des `Record` (identifiant, agent, longitude et latitude WGS 84, précision, début, fin) et renvoie un `QcReport` : codes de problème par soumission, voisins trop proches, synthèse par agent. Les doublons sont cherchés dans une grille de mailles légèrement plus grandes que le seuil, puis vérifiés par distance haversine.

`gis/monitoring.py` lit la couche importée (`records_from_layer`), en s'appuyant sur les colonnes enregistrées dans `kc_sync_meta` : questions de type `start` et `end` (ou colonnes `start` et `end`), colonne texte de la question géographique pour la précision. Il produit des couches mémoire (`qc_layer`, `coverage_layer`) et des styles (`style_layer`). Rien n'est écrit dans le GeoPackage importé.

## Publication

`core/privacy.py` classe les champs (`classify_field`, d'après le nom sans accents et le type de question) et traite les positions (`protect_point`, `aggregate`). La grille est en degrés : hauteur de maille fixe, largeur calculée à la latitude du centre de la ligne, pour garder des mailles d'à peu près *d* mètres de côté. Le déplacement aléatoire tire un point uniforme dans un anneau [d/5, d] avec `secrets.SystemRandom`.

`gis/publish.py` construit la copie publique en couche mémoire EPSG:4326 (`public_layer`), puis :

- `webmap_layer` et `zones_webmap_layer` préparent les données de `core/webmap.py` ; la couleur de chaque entité vient de `renderer.symbolForFeature()` de la couche source. Les deux couches gardent le même ordre d'entités ;
- `enable_temporal` règle `QgsVectorLayerTemporalProperties` (instant depuis un champ date, ou expression `to_datetime()` pour une date en texte, avec cumul) ;
- `export_postgis` passe par `QgsVectorLayerExporter` et refuse d'écraser sans `overwrite=True` ;
- `export_pmtiles` écrit un GeoPackage temporaire, puis `gdal.VectorTranslate(format="PMTiles")`.

`core/webmap.py` intègre les données dans des balises `<script type="application/json">` où `<`, `>` et `&` sont encodés en `\u003c`… Le code de la page écrit les valeurs avec `textContent`. Leaflet 1.9.4 est chargé avec son empreinte SRI ; la politique CSP n'autorise que unpkg.com et tile.openstreetmap.org.

Le test PostGIS (`test_postgis_export`) ne tourne que si `KC_TEST_PG` contient une chaîne de connexion vers une base de test avec PostGIS.

## Contrôles avant livraison

`scripts\check_release.bat` reproduit les contrôles automatiques de plugins.qgis.org : Flake8 (sans E501), Bandit, detect-secrets et `scripts/check_qt6_enums.py`. Ce dernier lit chaque `Classe.MEMBRE` importé de `qgis.*` et signale les valeurs d'énumération écrites sans leur nom d'énumération, y compris les alias de classe vers `Qgis` (`QgsMapLayerProxyModel.Filter`). Le script s'arrête en échec s'il reste un problème ; on ne construit le zip qu'après un passage complet.
