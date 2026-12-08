# Formulaire et couche d'exemple

Données entièrement fictives, pour essayer KoboConnector sans toucher à un vrai projet.

## Fichiers

- `koboconnector_test_form.xlsx` : formulaire XLSForm « KoboConnector - formulaire de test » (`form_id` : `koboconnector_test`), en français et en anglais.
- `sites_test.gpkg` : couche de points `sites_test`, 12 sites fictifs autour de Bamako, en WGS 84.

Les deux fichiers sont produits par `scripts/make_example.py` (Python de QGIS).

## Contenu du formulaire

| Question | Type | Règle |
|---|---|---|
| `nom_site` | texte | obligatoire |
| `menages` | entier | obligatoire, entre 0 et 5000 |
| `surface_ha` | décimal | supérieure à 0 |
| `statut` | choix unique (actif, inactif) | obligatoire |
| `services` | choix multiple (eau, école, centre de santé, marché) | |
| `date_visite` | date | pas dans le futur |
| `contact/responsable` | texte, dans un groupe | |
| `contact/telephone` | texte, dans un groupe | 8 à 15 chiffres, espaces ou « + » |
| `position` | point GPS | obligatoire |
| `code` | texte | |

## Champs de la couche

`nom_site`, `nb_menages`, `surface`, `statut`, `services`, `date_visite`, `responsable`, `tel`, `code_site`. Plusieurs noms diffèrent volontairement de ceux du formulaire, pour voir les propositions « à confirmer » de l'étape de correspondance.

## Résultat attendu à la validation

Après avoir confirmé les propositions et associé `responsable` et `tel` aux questions du groupe Contact : 8 entités valides et 4 en erreur.

| Entité | Erreur |
|---|---|
| 4 | nom du site manquant (obligatoire) |
| 6 | 9000 ménages, hors de la plage 0 à 5000 |
| 9 | statut « ferme », absent de la liste des choix |
| 12 | surface négative, numéro de téléphone invalide |

L'entité 5 a le statut « Actif » écrit avec une majuscule : elle est acceptée, parce que le plugin reconnaît aussi les choix par leur libellé.

## Essai complet

1. Importez `koboconnector_test_form.xlsx` dans KoboToolbox (*Nouveau › Importer un XLSForm*) et déployez-le. Utilisez de préférence un compte ou un projet réservé aux essais.
2. Ouvrez `sites_test.gpkg` dans QGIS.
3. Dans KoboConnector, *Envoyer vers Kobo* : choisissez la couche puis le formulaire, et suivez les étapes.
4. Commencez par un essai à blanc. Lancez ensuite l'envoi réel si le résultat vous convient.
5. Pour tester l'import et la synchronisation, importez ensuite le formulaire dans un nouveau GeoPackage.
