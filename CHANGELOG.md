# Historique des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Les numéros suivent le versionnage sémantique.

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
