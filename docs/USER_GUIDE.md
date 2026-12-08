# KoboConnector : guide d'utilisation

Version 1.2.0. Plugin QGIS publié par Allaye GUINDO.

KoboConnector relie QGIS à un serveur KoboToolbox. Il sert à trois choses :

- envoyer les entités d'une couche QGIS comme nouvelles soumissions d'un formulaire Kobo déjà déployé ;
- importer les soumissions d'un formulaire dans une couche GeoPackage ;
- comparer ensuite cette couche avec le serveur et appliquer les changements que vous acceptez.

La page **Suivi de collecte** aide ensuite à surveiller une collecte en cours à partir de la couche importée.

Le plugin ne crée pas de formulaire, ne modifie pas la structure d'un formulaire et ne supprime aucune soumission.

## 1. Installation

Voir [INSTALLATION.md](INSTALLATION.md). En résumé : QGIS 3.40 ou plus récent, puis *Extensions › Installer depuis un ZIP* avec `KoboConnector_<version>.zip`.

Après installation, le plugin apparaît dans la barre d'outils (icône verte) et dans le menu *Internet › KoboConnector*.

## 2. Se connecter

1. Ouvrez la page **Connexion**.
2. Donnez un nom au compte (par exemple « Projet terrain 2026 »).
3. Choisissez le serveur : KoboToolbox Global (`kf.kobotoolbox.org`), KoboToolbox EU (`eu.kobotoolbox.org`) ou un serveur personnalisé. Pour un serveur personnalisé, indiquez aussi l'adresse du serveur de collecte (KoboCAT) si le plugin ne la devine pas.
4. Collez votre clé API. Dans KoboToolbox, elle se trouve dans *Paramètres du compte › Sécurité › Clé API*.
5. Cliquez sur **Tester la connexion**, puis **Se connecter**.

Si la case « Mémoriser le jeton » est cochée, le jeton est rangé, chiffré, dans le gestionnaire d'authentification de QGIS. QGIS peut alors vous demander de créer ou de saisir son mot de passe principal. Si la case est décochée, le jeton reste en mémoire et disparaît à la fermeture de QGIS.

Vous pouvez enregistrer plusieurs comptes et passer de l'un à l'autre. Le jeton n'est jamais affiché en clair, sauf si vous cochez « Afficher » dans le formulaire de connexion, et il est masqué dans les journaux.

Seules les adresses `https://` sont acceptées. `http://` n'est permis que pour `localhost`, pour des essais sur un serveur local.

## 3. Formulaires Kobo

La page **Formulaires Kobo** liste les formulaires du compte : nom, identifiant, statut (déployé, brouillon, archivé), nombre de soumissions, dates et propriétaire. Le champ de recherche filtre sur le nom, l'identifiant et la description.

En sélectionnant un formulaire, vous voyez sa structure : libellés, nom des questions, types, questions obligatoires, contraintes et listes de choix. Deux boutons ouvrent directement l'envoi ou l'import pour ce formulaire.

## 4. Envoyer une couche vers Kobo

L'envoi se fait en sept étapes. Chaque entité de la couche devient une nouvelle soumission. Le formulaire lui-même n'est pas modifié.

### Étape 1 : couche

Choisissez une couche vecteur du projet. Vous pouvez limiter l'envoi aux entités sélectionnées ou à celles qui répondent à une expression QGIS. Les géométries sont reprojetées en WGS 84 (EPSG:4326) avant l'envoi, quel que soit le système de la couche.

### Étape 2 : formulaire

Choisissez le formulaire de destination. Seuls les formulaires déployés peuvent recevoir des soumissions. Le plugin vérifie aussi que votre compte a le droit d'ajouter des soumissions.

### Étape 3 : correspondance des champs

Le tableau associe chaque question Kobo à un champ de la couche, à la géométrie de l'entité ou à une valeur fixe. Le bouton **Proposer automatiquement** compare les noms et les libellés. Les statuts possibles :

| Statut | Sens |
|---|---|
| prête | correspondance sûre, rien à faire |
| à confirmer | proposition probable mais pas certaine ; cliquez sur **Confirmer les propositions** ou choisissez vous-même |
| ambiguë | plusieurs champs conviennent à peu près autant ; le plugin ne choisit pas à votre place |
| type à vérifier | les types diffèrent mais une conversion est possible |
| incompatible | la conversion n'est pas possible |
| obligatoire sans valeur | question obligatoire non associée |
| non renseignée | question laissée vide |

Une question de type GPS (geopoint, geotrace, geoshape) peut recevoir la géométrie de l'entité. Pour une couche de lignes ou de polygones envoyée vers un geopoint, le plugin peut utiliser un point situé à l'intérieur de la géométrie.

Les questions placées dans des groupes répétés ne peuvent pas être remplies depuis une couche, puisqu'une entité donne une seule soumission. Le plugin le signale.

Une correspondance peut être enregistrée comme modèle, puis rechargée pour un autre envoi vers le même formulaire. La page **Correspondance** liste les modèles enregistrés.

### Étape 4 : validation

Chaque entité est contrôlée avant l'envoi :

- questions obligatoires remplies ;
- valeurs convertibles dans le type attendu (entier, décimal, date, heure, date et heure) ;
- choix présents dans la liste du formulaire (par nom ou par libellé) ;
- géométrie présente, valide et dans les bornes longitude/latitude ;
- contraintes XLSForm, quand elles utilisent des fonctions que le plugin sait évaluer.

Une contrainte que le plugin ne sait pas évaluer est marquée « non vérifiée ». Elle n'est ni acceptée ni refusée à tort. Relisez ces cas avant l'envoi.

La liste des problèmes peut être exportée en CSV. Les entités en erreur ne sont pas envoyées.

### Étape 5 : aperçu

Les premières soumissions sont affichées telles qu'elles partiront vers Kobo.

### Étape 6 : confirmation

Le récapitulatif indique le nombre de soumissions qui seront créées, le formulaire et le serveur. Deux options :

- **Essai à blanc** : tout est préparé et vérifié, rien n'est envoyé ;
- **Écrire l'identifiant Kobo dans un champ** : après chaque envoi réussi, l'identifiant de la soumission (instanceID) est écrit dans le champ choisi. La couche passe en mode édition ; enregistrez-la ensuite.

### Étape 7 : rapport

Le rapport donne le nombre de soumissions créées, de doublons reconnus par le serveur, d'échecs et d'entités ignorées, avec le détail des erreurs.

### Reprendre un envoi interrompu

Chaque envoi tient un journal. Chaque soumission reçoit un identifiant calculé à partir de l'envoi et de l'entité. Si l'envoi s'arrête (coupure réseau, annulation, fermeture de QGIS), le lien **Reprendre un envoi interrompu** relance les entités restantes. Une entité déjà reçue par le serveur est reconnue comme doublon et n'est pas créée une deuxième fois.

## 5. Importer depuis Kobo

1. Choisissez le formulaire.
2. Filtres facultatifs : période de soumission, liste d'identifiants Kobo (`_id`, par exemple `120, 135-140`), statut de validation, nombre maximal de soumissions. **Compter les soumissions** donne le nombre correspondant avant l'import.
3. Choisissez la géométrie de la couche (par défaut, la première question GPS), le fichier GeoPackage et le nom de la couche.
4. Options : remplacer les codes des choix par leurs libellés, télécharger les pièces jointes.

La couche contient une colonne par question, plus des colonnes système : `kobo_id`, `kobo_uuid`, `instance_id`, `submitted_at`, `submitted_by`, `validation`, `form_version`, et les colonnes de suivi `kc_hash`, `kc_local_hash`, `kc_sync_status`, `kc_synced_at`, `kc_media`.

Les pièces jointes sont rangées à côté du GeoPackage, dans `<nom_couche>_media/<kobo_id>/`. La colonne `kc_media` donne leurs chemins relatifs.

Les réponses des groupes répétés sont gardées sous forme de texte JSON, dans une colonne par groupe.

## 6. Synchronisation

La page **Synchronisation** liste les couches du projet issues d'un import KoboConnector. **Comparer avec Kobo** classe chaque soumission :

| Catégorie | Sens |
|---|---|
| nouvelle | présente sur Kobo, absente de la couche |
| modifiée sur Kobo | changée sur le serveur depuis l'import |
| modifiée dans QGIS | changée dans la couche depuis l'import |
| conflit | changée des deux côtés |
| supprimée sur Kobo | absente du serveur ; l'entité est seulement marquée, jamais effacée |
| inchangée | identique des deux côtés |

Rien n'est appliqué avant que vous cliquiez sur **Appliquer**. Pour chaque conflit, vous choisissez la version à garder.

Si le formulaire a été redéployé avec de nouvelles questions, la comparaison l'indique et **Appliquer** crée les colonnes correspondantes dans la couche. Les entités déjà présentes gardent leurs valeurs, avec ces colonnes vides ; les soumissions faites avec la nouvelle version arrivent avec leurs réponses. Une question retirée du formulaire garde sa colonne dans la couche. Un changement de type d'une question existante n'est pas pris en compte : dans ce cas, réimportez le formulaire.

L'option « Envoyer vers Kobo les modifications faites dans QGIS » est décochée par défaut. Si vous la cochez, seules les valeurs simples et la position GPS sont envoyées vers les soumissions existantes. Les groupes répétés, les pièces jointes et les suppressions ne le sont pas.

KoboConnector ne propose pas une synchronisation bidirectionnelle complète. Il compare, liste et applique ce que vous acceptez.

### Synchronisation automatique

Pendant la session QGIS, le plugin peut vérifier le serveur à intervalle régulier (15 minutes par défaut). En automatique, seules les nouvelles soumissions et les colonnes des nouvelles questions sont ajoutées. Les mises à jour et les conflits attendent votre confirmation. La synchronisation automatique s'arrête à la fermeture de QGIS.

## 7. Suivi de collecte

Cette page travaille sur une couche importée par KoboConnector. Elle ne modifie ni la couche ni ses informations de synchronisation : ses résultats sont de nouvelles couches, ajoutées au projet. Ce sont des couches temporaires ; pour les garder, faites clic droit › Rendre permanent dans le panneau des couches.

### Couleurs de la couche

Trois styles sont proposés :

- **par agent** : une couleur par compte KoboCollect (`submitted_by`) ;
- **par statut de validation** : approuvée en vert, non approuvée en rouge, en attente en orange, sans statut en gris ;
- **par jour de soumission** : du plus clair (premier jour) au plus foncé (dernier jour).

### Contrôle qualité

Le contrôle signale les soumissions suivantes :

| Problème | Règle |
|---|---|
| Sans position | la soumission n'a pas de géométrie |
| GPS imprécis | précision du géopoint (4e nombre de la valeur Kobo) au-dessus du seuil, 20 m par défaut |
| Entretien trop court | moins de 5 minutes entre les questions `start` et `end` |
| Entretien trop long | plus de 180 minutes entre `start` et `end` |
| Position en double | une autre soumission se trouve à moins de 10 m |
| Hors de la zone d'étude | le point n'est dans aucun polygone de la couche choisie comme zone d'étude |

Chaque seuil se règle ; à 0, le contrôle correspondant est désactivé. Si le formulaire n'a pas de questions `start` et `end`, ou si la géométrie vient de `_geolocation` (sans précision), ces contrôles sont sautés.

Le résultat comprend :

- une couche « contrôle qualité » avec les soumissions signalées, colorées selon leur premier problème. Ses colonnes donnent tous les problèmes, la précision, la durée et les identifiants des soumissions trop proches ;
- un tableau par agent : nombre de soumissions, nombre de soumissions signalées, durée médiane d'entretien ;
- un tableau par problème.

Une soumission signalée n'est pas forcément fausse : deux ménages voisins peuvent être à moins de 10 m, et un entretien court peut être une visite sans réponse. Le contrôle sert à savoir quoi vérifier en priorité.

### Couverture par zone

Choisissez une couche de polygones (communes, villages, zones d'énumération). Le plugin compte les soumissions de chaque zone et crée une couche « couverture ». Si la couche de zones a un champ numérique d'objectif (nombre d'enquêtes prévues), choisissez-le : la couche est alors colorée selon le taux de réalisation, de rouge (moins de 25 %) à vert foncé (100 % et plus). Sans objectif, elle est colorée selon le nombre de soumissions.

Une soumission située dans deux zones qui se chevauchent est comptée dans chacune. Une zone dont l'objectif est vide ou nul n'a pas de taux et n'est pas dessinée.

## 8. Publication

Cette page prépare une copie d'une couche à montrer en dehors de l'équipe. Elle accepte toute couche vectorielle du projet ; pour une couche importée par KoboConnector, elle connaît aussi le type de chaque question. La couche d'origine ne change jamais.

### Champs publiés

La liste montre tous les champs de la couche. Sont décochés d'office :

| Raison | Exemples |
|---|---|
| donnée personnelle | nom, prénom, téléphone, courriel, adresse, CNI, NINA, passeport, date de naissance |
| agent ou appareil | `submitted_by`, agent, enquêteur, superviseur, identifiant de l'appareil |
| pièce jointe | questions photo, audio, vidéo, fichier |
| position ou GPS | colonne texte du géopoint, précision, latitude, longitude |
| champ technique | identifiants internes, empreintes et état de synchronisation |

La détection repose sur le nom des champs et le type des questions. Elle peut se tromper dans les deux sens : `nom_site` est décoché alors qu'il désigne un lieu, et un champ appelé `q12` qui contient un nom ne sera pas repéré. Relisez la liste avant chaque publication. « Tout cocher » et « Suggestion » permettent de repartir de zéro.

### Positions

| Traitement | Ce qui est publié |
|---|---|
| Grille | chaque point au centre de sa maille (250 m par défaut) |
| Déplacement aléatoire | chaque point déplacé au hasard, d'au moins un cinquième et d'au plus la distance choisie ; le tirage change à chaque export |
| Comptage par maille | des carrés avec le nombre de soumissions, sans aucun autre champ ; les mailles sous le minimum (5 par défaut) ne sont pas publiées |
| Positions exactes | la position d'origine, à réserver aux lieux publics |

Une ligne ou un polygone (parcelle, contour de concession) devient le point de sa surface : sa forme exacte pourrait désigner un ménage.

« Couche publique dans QGIS » ajoute au projet la copie telle qu'elle sera publiée, pour la vérifier avant l'export.

### Carte web autonome

« Exporter la carte HTML… » produit un seul fichier, à envoyer par courriel ou à déposer sur un site. La carte reprend les couleurs du style de la couche dans QGIS (par exemple le style par statut de validation de la page Suivi de collecte). Si ce style repose sur un champ retiré, comme l'agent, la carte prend une couleur unique et n'a pas de légende, car celle-ci citerait les valeurs du champ.

Une couche de zones peut être ajoutée sous les points, par exemple la couche de couverture. Si un champ de date est choisi, un curseur montre la collecte jour par jour, avec un bouton Lecture. En comptage par maille il n'y a pas de curseur : un cumul jour par jour ferait réapparaître des mailles sous le minimum.

Pour s'afficher, la carte a besoin d'internet : la bibliothèque Leaflet vient d'unpkg.com et le fond de carte d'OpenStreetMap. Le fichier vérifie l'empreinte de Leaflet avant de l'exécuter.

### Vue dans le temps

« Activer dans QGIS » règle les propriétés temporelles de la couche d'origine sur le champ de date choisi, en cumulant les soumissions. Ouvrez ensuite le contrôleur temporel (Vue > Panneaux > Contrôleur temporel), choisissez une animation par jour et lancez la lecture. « Désactiver » remet la couche dans son état normal. Le tableau donne le nombre de soumissions par jour et le cumul.

### PostGIS

Choisissez une connexion PostgreSQL déjà créée dans le navigateur de QGIS, un schéma et un nom de table. C'est la copie publique qui part. Si la table existe déjà, le plugin demande avant de la remplacer.

### Tuiles PMTiles

Un fichier `.pmtiles` contient des tuiles vectorielles, lisibles par MapLibre, OpenLayers ou QGIS, et s'héberge sur n'importe quel serveur de fichiers. Choisissez les niveaux de zoom minimum et maximum (4 et 14 par défaut). L'export demande le pilote PMTiles de GDAL 3.8 ou plus, présent dans QGIS 3.40.

## 9. Rapports

La page **Rapports** reprend l'historique des envois, imports et synchronisations, avec leurs chiffres. L'historique s'exporte en CSV (séparateur point-virgule, compatible Excel) ou en Excel (.xlsx).

## 10. Paramètres

- langue de l'interface (celle de QGIS, français ou anglais) ;
- dossier par défaut des GeoPackage importés ;
- délai d'attente des requêtes (60 s par défaut) ;
- nombre de soumissions par page lors des imports (300 par défaut ; baissez-le si le serveur répond par des erreurs 502 sur de gros formulaires) ;
- pause entre deux envois (0 ms par défaut) ;
- langue des libellés de formulaire ;
- vérification des contraintes XLSForm avant l'envoi ;
- suppression de tous les comptes et jetons enregistrés.

Les données du plugin (historique, journaux d'envoi, modèles de correspondance) sont dans le dossier de profil QGIS, sous `koboconnector/`.

## 11. Messages d'erreur fréquents

| Message | Que faire |
|---|---|
| Clé API refusée | Vérifiez la clé dans KoboToolbox. Une clé régénérée invalide l'ancienne. |
| Accès refusé | Le compte n'a pas le droit demandé sur ce formulaire (voir ou ajouter des soumissions). Demandez au propriétaire. |
| Formulaire non déployé | Déployez le formulaire dans KoboToolbox avant d'y envoyer des données. |
| Délai dépassé / erreur serveur | Réessayez plus tard ou réduisez la taille des pages dans les paramètres. |
| Doublon | La soumission existe déjà sur le serveur ; rien n'a été créé. |
| Conflit d'identifiant | Une soumission avec le même identifiant mais un contenu différent existe déjà. |

Le détail technique de chaque erreur est écrit dans le *Journal des messages* de QGIS, onglet KoboConnector, avec le jeton masqué.

## 12. Limites connues

- Les groupes répétés ne peuvent pas être envoyés depuis une couche.
- Les pièces jointes ne sont pas envoyées vers Kobo.
- Certaines contraintes XLSForm ne sont pas évaluées par le plugin (voir l'étape 4).
- L'envoi, l'import et la synchronisation ont été testés sur KoboToolbox Global. Les serveurs EU et personnalisés suivent la même API mais n'ont pas été testés.
- Le téléchargement des pièces jointes n'a pas été testé sur un vrai serveur.
- Pour un nouveau formulaire, commencez par un essai à blanc, puis par quelques entités sélectionnées.
