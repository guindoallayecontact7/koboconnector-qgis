# KoboConnector

*Connect. Transfer. Synchronize.*

Plugin QGIS qui relie QGIS et KoboToolbox. Publié et développé par Allaye GUINDO. Licence GPL v2 ou ultérieure.

Version 1.2.0. QGIS 3.40 ou plus récent.

## Ce que fait le plugin

- **Connexion** : plusieurs comptes, serveurs KoboToolbox Global, EU ou personnalisé, clé API rangée dans le gestionnaire d'authentification de QGIS.
- **Formulaires** : liste, recherche, statut, nombre de soumissions et structure de chaque formulaire.
- **Envoi vers Kobo** : un assistant en sept étapes transforme les entités d'une couche en soumissions d'un formulaire déployé. Correspondance des champs avec propositions automatiques (jamais silencieuses en cas de doute), contrôle des valeurs et des contraintes, aperçu, essai à blanc, reprise d'un envoi interrompu sans doublon.
- **Import depuis Kobo** : soumissions vers GeoPackage, avec filtres (dates, identifiants, statut de validation), pièces jointes et identifiants Kobo conservés.
- **Synchronisation** : comparaison d'une couche importée avec le serveur (nouvelles, modifiées, supprimées, conflits). Rien n'est écrasé sans confirmation. Vérification automatique pendant la session QGIS, limitée à l'ajout des nouvelles soumissions.
- **Suivi de collecte** : couleurs par agent, statut ou jour, contrôle qualité des soumissions, couverture par zone.
- **Publication** : copie publique d'une couche (champs sensibles retirés, positions généralisées), carte web en un seul fichier HTML avec curseur de dates, table PostGIS, tuiles PMTiles, vue dans le temps dans QGIS.
- **Rapports** : historique des opérations, export CSV et Excel.
- Interface en français et en anglais. Les opérations longues tournent en tâche de fond et peuvent être annulées.

Le plugin ne crée, ne modifie ni ne supprime aucun formulaire, et ne supprime aucune soumission.

## Documentation

- [Installation](docs/INSTALLATION.md)
- [Guide d'utilisation](docs/USER_GUIDE.md)
- [Documentation technique](docs/TECHNICAL_DOCUMENTATION.md)
- [Référence de l'API Python](docs/API_REFERENCE.md)
- [Formulaire et couche d'exemple](examples/README.md)
- [Historique des versions](CHANGELOG.md)

## Organisation du dépôt

```
koboconnector/     le plugin (dossier à installer)
docs/              documentation
examples/          formulaire XLSForm et couche de test (données fictives)
tests/             tests unitaires et d'intégration QGIS
scripts/           génération des icônes, construction du ZIP
dist/              ZIP installable
run_tests.bat      lance tous les tests avec le Python de QGIS
```

## État des tests (1.0.0)

- 63 tests automatiques (API simulée, couches QGIS temporaires) : tous réussis.
- En lecture seule sur un vrai compte KoboToolbox Global : connexion, formulaires, comptage, filtres, import paginé de 796 soumissions, analyse de synchronisation.
- Chargement, ouverture et déchargement dans QGIS Desktop 3.44.15 sous Windows 11.
- Sur un formulaire de test déployé sur KoboToolbox Global : envoi (avec interruption, reprise et renvoi sans doublon), envoi par l'assistant complet avec écriture des identifiants dans la couche, import puis synchronisation avec envoi des modifications locales et résolution d'un conflit.
- Pas encore testé contre un vrai serveur : le téléchargement des pièces jointes, les serveurs EU et personnalisés.

## English summary

KoboConnector is a QGIS plugin (3.40+) that sends layer features as new submissions to deployed KoboToolbox forms, imports submissions into GeoPackage layers and compares those layers with the server. It also monitors a collection (quality checks, coverage by zone) and publishes a public copy of a layer, with sensitive fields removed and positions generalised, as a standalone HTML web map, a PostGIS table or a PMTiles file. Tokens are stored in the QGIS authentication manager. The interface is available in French and English. Version 1.0.0 was tested against a live KoboToolbox Global server (sending, resume, import, synchronization).
