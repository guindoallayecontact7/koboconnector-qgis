# Installation de KoboConnector

## Prérequis

- QGIS 3.40 LTR ou plus récent (testé avec QGIS 3.44.15 sous Windows 11).
- Un compte KoboToolbox et sa clé API.
- Aucune bibliothèque Python à installer : le plugin utilise `requests`, livré avec QGIS. L'export Excel des rapports utilise `openpyxl`, également présent dans QGIS sous Windows. S'il manque, l'export CSV reste disponible.

## Depuis le fichier ZIP

1. Dans QGIS : *Extensions › Installer/Gérer les extensions › Installer depuis un ZIP*.
2. Choisissez `KoboConnector_<version>.zip`.
3. Cliquez sur *Installer l'extension*.

Le ZIP contient directement le dossier `koboconnector/`, comme l'attend QGIS.

## Installation manuelle

Copiez le dossier `koboconnector/` dans le dossier des extensions du profil QGIS :

```
%APPDATA%\QGIS\QGIS3\profiles\<profil>\python\plugins\
```

Redémarrez QGIS, puis activez KoboConnector dans le gestionnaire d'extensions.

## Mise à jour

Installez le nouveau ZIP par-dessus l'ancien. Les comptes, l'historique, les journaux d'envoi et les modèles de correspondance sont conservés : ils sont rangés dans le profil QGIS (`koboconnector/` et gestionnaire d'authentification), pas dans le dossier du plugin.

## Désinstallation

Avant de désinstaller, vous pouvez supprimer les comptes et jetons enregistrés dans *Paramètres › Supprimer tous les comptes et jetons enregistrés*. Désinstallez ensuite le plugin depuis le gestionnaire d'extensions.

## Lancer les tests (développeurs)

Depuis le dossier du projet, sous Windows :

```
run_tests.bat
```

Le script utilise le Python de QGIS (`python-qgis-ltr.bat`). Il lance les tests unitaires (API simulée) et les tests d'intégration QGIS (couches mémoire et GeoPackage temporaires). Ces tests n'utilisent aucun serveur réel ni aucune donnée personnelle.
