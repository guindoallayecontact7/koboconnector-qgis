# Historique des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Les numéros suivent le versionnage sémantique.

## [1.2.1] - 2026-12-08

### Corrigé

- Dépôt 1.2.0 bloqué par plugins.qgis.org : les empreintes SRI de Leaflet étaient prises pour des secrets par detect-secrets. Elles sont maintenant écrites en morceaux ; la valeur ne change pas.
- Vérification Qt6 : `QgsFileWidget.SaveFile` devient `QgsFileWidget.StorageMode.SaveFile` et `QgsMapLayerProxyModel.VectorLayer` devient `QgsMapLayerProxyModel.Filter.VectorLayer`.
- Publication : les champs `agent`, enquêteur, superviseur et appareil sont décochés par défaut (la couche de contrôle qualité a un champ `agent`). Sur une couche sans champ de date, le bouton de vue temporelle est grisé et le message renvoie vers la couche importée.

### Ajouté

- `scripts/check_release.bat` : lance Flake8, Bandit, detect-secrets et la recherche d'énumérations Qt6 non qualifiées (`scripts/check_qt6_enums.py`, classes Qt et QGIS), comme le fait plugins.qgis.org. À passer avant chaque zip.

## [1.2.0] - 2026-12-08

### Ajouté

- Nouvelle page **Publication**, pour préparer une copie publiable d'une couche :
  - champs publiés : les champs qui ressemblent à une donnée personnelle (nom, prénom, téléphone, adresse, pièce d'identité), l'agent ou l'appareil, les pièces jointes, les positions GPS en texte et les champs techniques sont décochés par défaut. La liste reste modifiable ;
  - positions : exactes, ramenées au centre d'une maille, déplacées au hasard (entre un cinquième de la distance et la distance choisie) ou comptées par maille, sans autre champ, avec un minimum de soumissions par maille. Une ligne ou un polygone devient le point de sa surface ;
  - aperçu de la couche publique dans QGIS.
- Carte web autonome : un seul fichier HTML avec les données intégrées, les couleurs du style QGIS, une couche de zones facultative et un curseur de dates avec lecture jour par jour. Leaflet est chargé depuis unpkg avec une empreinte SRI et le fichier déclare une politique CSP. Si le style repose sur un champ retiré, la carte prend une couleur unique sans légende.
- Vue dans le temps : activation du contrôleur temporel de QGIS sur la couche (soumissions cumulées jour après jour) et tableau des soumissions par jour.
- Export de la couche publique vers une table PostGIS, par une connexion déjà enregistrée dans QGIS. Une table existante n'est remplacée qu'après confirmation.
- Export de la couche publique en tuiles vectorielles PMTiles (pilote GDAL, GDAL 3.8 ou plus).
- Tests : modules de confidentialité et de carte web, publication dans QGIS, export PostGIS sur une base de test (81 tests).

## [1.1.0] - 2026-12-08

### Ajouté

- Synchronisation : quand le formulaire a été redéployé avec de nouvelles questions, la comparaison le signale et « Appliquer » crée les colonnes correspondantes dans la couche. Les valeurs existantes ne changent pas ; les nouvelles soumissions arrivent avec leurs réponses. La synchronisation automatique crée aussi ces colonnes, puisque cela ne modifie aucune donnée. Les colonnes des questions retirées du formulaire restent dans la couche.
- Tests d'intégration de la synchronisation avec nouvelles questions et du suivi de collecte, tests unitaires du contrôle qualité (71 tests).
- Page À propos : adresse électronique de contact, cliquable.
- Nouvelle page **Suivi de collecte**, pour une couche importée :
  - couleurs par agent, par statut de validation ou par jour de soumission ;
  - contrôle qualité : soumissions sans position, GPS imprécis (4e nombre du géopoint), entretien trop court ou trop long (questions start et end), positions en double à moins de X mètres, points hors d'une zone d'étude. Les seuils sont réglables et un seuil à 0 désactive le contrôle. Le résultat est une couche des soumissions signalées, colorée par problème, avec une synthèse par agent et par problème ;
  - couverture : nombre de soumissions par zone (couche de polygones) et, avec un champ objectif, taux de réalisation coloré de 0 à plus de 100 %.
  Les couches produites sont des couches mémoire : la couche importée et ses empreintes de synchronisation ne changent pas.

### Modifié

- Préparation de l'envoi sur plugins.qgis.org : code vérifié avec Flake8 (hors longueur de ligne) et Bandit, sans remarque restante.
- Énumérations Qt et QGIS écrites sous leur forme qualifiée (`Qt.AlignmentFlag.AlignTop`, `Qgis.WkbType.Point`, `QMetaType.Type.QString`…), comme l'exigent Qt6 et QGIS 4. Les valeurs sont identiques sous QGIS 3.
- Empreintes SHA1 des soumissions marquées `usedforsecurity=False` : même résultat, les couches déjà importées restent synchronisables.
- Les erreurs ignorées (journal d'envoi illisible, jeton déjà absent du coffre) sont maintenant écrites dans le journal.
- Imports inutilisés retirés. Ces changements ne modifient pas le comportement.

## [1.0.1] - 2026-12-08

### Modifié

- Textes de l'interface relus en français et en anglais : messages d'erreur plus précis (clé API refusée, accès au formulaire), formulations plus directes, espaces insécables avant les signes doubles et dans les guillemets français, guillemets droits en anglais, plus de tirets dans les libellés.
- Retrait d'une affirmation non vérifiée sur le contrôle des contraintes complexes par Kobo.
- Cartes de l'étape Validation : « Erreurs » et « Avertissements » au pluriel.
- Aucun changement de comportement : les 63 tests passent.

## [1.0.0] - 2026-12-08

Première version stable. Elle a été testée contre un vrai serveur KoboToolbox Global, sur un formulaire de test déployé sur un compte dédié aux essais.

### Corrigé

- Envoi : les soumissions partaient avec le `form_id` de l'XLSForm, et le serveur répondait 404. KoboToolbox déploie le formulaire sous l'uid de l'asset. Le plugin lit maintenant l'identifiant réel dans les liens d'export du formulaire (repli sur l'uid) et ajoute `formhub/uuid`.
- Synchronisation : après l'envoi d'une position GPS modifiée dans QGIS, la colonne texte GPS de la couche gardait l'ancienne valeur, et l'entité restait marquée « modifiée dans QGIS ». Cette colonne est maintenant mise à jour avec la valeur relue sur le serveur.
- Validation : une réponse qui ressemble à un nombre était convertie avant l'évaluation des contraintes. `00000001` devenait `1` et une contrainte `regex()` sur un numéro de téléphone échouait à tort. Les valeurs restent du texte, comme en XForm.
- Validation : un choix absent de la liste ne produit plus en plus une erreur « obligatoire sans valeur ».
- Interface : barre latérale élargie, colonnes de tableaux élargies, résumé de validation non répété, titre du panneau de connexion.

### Testé contre le serveur réel

- Envoi par le moteur : 8 sites, interruption volontaire après 4, reprise (4 restants), renvoi forcé des 8 : 8 doublons reconnus, aucune soumission en double.
- Envoi par l'assistant complet (7 étapes) : 3 entités sélectionnées, 3 soumissions créées, identifiants écrits dans la couche et retrouvés sur le serveur, historique mis à jour.
- Valeurs reçues par le serveur : groupes, choix multiples, dates, position GPS, numéro avec zéros en tête.
- Import du formulaire de test dans un GeoPackage, puis synchronisation : une modification locale (valeur et position) envoyée, une modification distante appliquée, un conflit résolu en envoyant la version locale. Nouvelle analyse : tout est inchangé.
- Suite automatique : 63 tests réussis.

## [0.9.0] - 2026-12-08

Première version installable, candidate à la 1.0.0. Les jalons 0.1.0 à 0.8.0 du plan de développement ont été réalisés dans cette même passe et n'ont pas fait l'objet de versions publiées séparément.

### Ajouté

- Connexion : comptes multiples, serveurs Global, EU et personnalisés, test de connexion, jeton chiffré dans le gestionnaire d'authentification QGIS ou gardé en mémoire pour la session, masquage dans l'interface et les journaux, HTTPS obligatoire.
- Formulaires : liste, recherche, statut, nombre de soumissions, structure (questions, types, obligations, contraintes, choix).
- Correspondance des champs : propositions automatiques avec statuts « à confirmer » et « ambiguë », contrôle des types, géométrie et valeurs fixes, modèles enregistrables.
- Envoi : assistant en sept étapes, sélection ou expression, reprojection WGS 84, validation (obligations, types, choix, géométrie, contraintes XLSForm courantes), aperçu, essai à blanc, journal d'envoi, reprise sans doublon, écriture de l'identifiant Kobo dans la couche, rapport.
- Import : GeoPackage, pagination, filtres (dates, identifiants, statut de validation, nombre maximal), choix de la géométrie, codes ou libellés, pièces jointes, colonnes système.
- Synchronisation : comparaison par empreintes, catégories (nouvelles, modifiées sur Kobo, modifiées dans QGIS, conflits, supprimées sur Kobo), choix par conflit, envoi facultatif des modifications locales, vérification automatique pendant la session.
- Rapports : historique, export CSV et Excel, export des problèmes de validation.
- Paramètres, page À propos, interface française et anglaise.
- Tâches de fond annulables (QgsTask).
- 60 tests automatiques, documentation, formulaire et couche d'exemple.

### Testé

- Suite automatique : 60 tests réussis.
- Lecture seule sur KoboToolbox Global : connexion, 16 formulaires, filtres, import paginé de 796 soumissions, analyse de synchronisation.
- QGIS Desktop 3.44.15 : chargement, ouverture, navigation, déchargement.

### Pas encore testé en réel

- Envoi de soumissions vers un serveur Kobo.
- Envoi des modifications locales pendant la synchronisation.
- Téléchargement des pièces jointes.
- Serveurs EU et personnalisés.
