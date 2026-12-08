"""Textes de l'interface en français et en anglais.

Un simple dictionnaire plutôt que des fichiers .ts/.qm : pas d'étape de compilation, et
les messages d'erreur partagés avec le cœur restent au même endroit.
"""

_LANG = "fr"

T = {
    # ------------------------------------------------------------------ navigation
    "nav.dashboard": ("Tableau de bord", "Dashboard"),
    "nav.connection": ("Connexion", "Connection"),
    "nav.forms": ("Formulaires Kobo", "Kobo forms"),
    "nav.export": ("Envoyer vers Kobo", "Export to Kobo"),
    "nav.import": ("Importer depuis Kobo", "Import from Kobo"),
    "nav.mapping": ("Correspondance", "Field mapping"),
    "nav.sync": ("Synchronisation", "Synchronization"),
    "nav.reports": ("Rapports", "Reports"),
    "nav.settings": ("Paramètres", "Settings"),
    "nav.about": ("À propos", "About"),
    "app.slogan": ("Connect. Transfer. Synchronize.", "Connect. Transfer. Synchronize."),
    "app.not_connected": ("Non connecté", "Not connected"),
    "app.connected_as": ("Connecté : {user} · {server}", "Connected: {user} · {server}"),

    # ------------------------------------------------------------------ commun
    "btn.refresh": ("Actualiser", "Refresh"),
    "btn.next": ("Suivant", "Next"),
    "btn.back": ("Précédent", "Back"),
    "btn.cancel": ("Annuler", "Cancel"),
    "btn.close": ("Fermer", "Close"),
    "btn.browse": ("Parcourir…", "Browse…"),
    "btn.save": ("Enregistrer", "Save"),
    "btn.delete": ("Supprimer", "Delete"),
    "btn.open_folder": ("Ouvrir le dossier", "Open folder"),
    "common.yes": ("oui", "yes"),
    "common.no": ("non", "no"),
    "common.never": ("jamais", "never"),
    "common.loading": ("Chargement…", "Loading…"),
    "common.working": ("Traitement en cours…", "Working…"),
    "common.cancelled": ("Opération annulée.", "Operation cancelled."),
    "common.need_connection": ("Connectez-vous d'abord à un compte KoboToolbox (page Connexion).",
                               "Connect to a KoboToolbox account first (Connection page)."),
    "common.duration": ("{s} s", "{s} s"),
    "common.choose_form": ("Choisissez un formulaire.", "Choose a form."),
    "common.choose_layer": ("Choisissez une couche.", "Choose a layer."),

    # ------------------------------------------------------------------ tableau de bord
    "dash.title": ("Vue d'ensemble", "Overview"),
    "dash.connection": ("Connexion Kobo", "Kobo connection"),
    "dash.forms": ("Formulaires", "Forms"),
    "dash.submissions": ("Soumissions sur le serveur", "Submissions on server"),
    "dash.sent": ("Soumissions envoyées", "Submissions sent"),
    "dash.imported": ("Soumissions importées", "Submissions imported"),
    "dash.errors": ("Erreurs", "Errors"),
    "dash.last_sync": ("Dernière synchronisation", "Last synchronization"),
    "dash.activity": ("Activité récente", "Recent activity"),
    "dash.no_activity": ("Aucune opération pour l'instant. Commencez par la page Connexion.",
                         "No operations yet. Start on the Connection page."),
    "dash.quick": ("Actions rapides", "Quick actions"),

    # ------------------------------------------------------------------ connexion
    "conn.title": ("Détails du compte", "Account details"),
    "conn.accounts": ("Comptes enregistrés", "Saved accounts"),
    "conn.new": ("Nouveau compte", "New account"),
    "conn.name": ("Nom du compte", "Account name"),
    "conn.server": ("Serveur", "Server"),
    "conn.custom": ("Serveur personnalisé", "Custom server"),
    "conn.url": ("Adresse du serveur", "Server address"),
    "conn.kc_url": ("Serveur de collecte (KoboCAT)", "Collection server (KoboCAT)"),
    "conn.kc_hint": ("Déduit automatiquement ; à modifier seulement pour un serveur privé atypique.",
                     "Filled in automatically; change it only for an unusual private server."),
    "conn.token": ("Clé API (jeton)", "API key (token)"),
    "conn.token_hint": ("Dans KoboToolbox : Paramètres du compte › Sécurité › Clé API.",
                        "In KoboToolbox: Account settings › Security › API key."),
    "conn.token_saved": ("Jeton enregistré ({masked}). Laissez vide pour le conserver.",
                         "Token saved ({masked}). Leave empty to keep it."),
    "conn.show": ("Afficher", "Show"),
    "conn.remember": ("Mémoriser le jeton dans le gestionnaire d'authentification QGIS (chiffré)",
                      "Store the token in the QGIS authentication manager (encrypted)"),
    "conn.remember_hint": ("Décoché, le jeton est oublié à la fermeture de QGIS.",
                           "Unchecked, the token is forgotten when QGIS closes."),
    "conn.test": ("Tester la connexion", "Test connection"),
    "conn.connect": ("Se connecter", "Connect"),
    "conn.disconnect": ("Se déconnecter", "Disconnect"),
    "conn.delete": ("Supprimer le compte", "Delete account"),
    "conn.delete_confirm": ("Supprimer le compte « {name} » et son jeton enregistré ?",
                            "Delete the account \"{name}\" and its stored token?"),
    "conn.testing": ("Vérification auprès de {server}…", "Checking with {server}…"),
    "conn.test_ok": ("Connexion réussie : compte « {user} », {forms} formulaire(s) visible(s).",
                     "Connection succeeded: account \"{user}\", {forms} form(s) visible."),
    "conn.connected": ("Connecté au compte « {user} ».", "Connected to account \"{user}\"."),
    "conn.disconnected": ("Déconnecté. Le jeton reste enregistré tant que vous ne supprimez pas le compte.",
                          "Disconnected. The token stays stored until you delete the account."),
    "conn.missing_token": ("Saisissez la clé API du compte.", "Enter the account API key."),
    "conn.missing_name": ("Donnez un nom à ce compte (par exemple « Projet Mali »).",
                          "Give this account a name (for example \"Mali project\")."),
    "conn.saved": ("Compte enregistré.", "Account saved."),
    "conn.auth_store_failed": ("Le jeton n'a pas pu être enregistré dans le gestionnaire d'authentification QGIS "
                               "({detail}). Il est gardé pour cette session seulement.",
                               "The token could not be stored in the QGIS authentication manager ({detail}). "
                               "It is kept for this session only."),
    "conn.status": ("Statut", "Status"),

    # ------------------------------------------------------------------ formulaires
    "forms.title": ("Formulaires du compte", "Account forms"),
    "forms.search": ("Rechercher un formulaire (nom, identifiant, description)…",
                     "Search a form (name, ID, description)…"),
    "forms.filter_all": ("Tous", "All"),
    "forms.filter_deployed": ("Déployés", "Deployed"),
    "forms.filter_draft": ("Brouillons", "Drafts"),
    "forms.filter_archived": ("Archivés", "Archived"),
    "forms.col.name": ("Nom", "Name"),
    "forms.col.uid": ("Identifiant", "ID"),
    "forms.col.status": ("Statut", "Status"),
    "forms.col.subs": ("Soumissions", "Submissions"),
    "forms.col.modified": ("Modifié le", "Modified"),
    "forms.col.created": ("Créé le", "Created"),
    "forms.col.owner": ("Propriétaire", "Owner"),
    "forms.col.last": ("Dernière soumission", "Last submission"),
    "forms.count": ("{n} formulaire(s)", "{n} form(s)"),
    "forms.structure": ("Structure du formulaire", "Form structure"),
    "forms.q.name": ("Question", "Question"),
    "forms.q.label": ("Libellé", "Label"),
    "forms.q.type": ("Type", "Type"),
    "forms.q.required": ("Obligatoire", "Required"),
    "forms.q.constraint": ("Contrainte", "Constraint"),
    "forms.q.choices": ("Choix", "Choices"),
    "forms.use_export": ("Envoyer des entités vers ce formulaire", "Send features to this form"),
    "forms.use_import": ("Importer ses soumissions", "Import its submissions"),
    "forms.description": ("Description", "Description"),
    "forms.loading_detail": ("Lecture de la structure…", "Reading structure…"),
    "status.deployed": ("déployé", "deployed"),
    "status.draft": ("brouillon", "draft"),
    "status.archived": ("archivé", "archived"),

    # ------------------------------------------------------------------ couches
    "layer.title": ("Couche QGIS", "QGIS layer"),
    "layer.choose": ("Couche", "Layer"),
    "layer.geometry": ("Géométrie", "Geometry"),
    "layer.crs": ("Système de coordonnées", "Coordinate system"),
    "layer.count": ("Entités", "Features"),
    "layer.selected": ("Sélectionnées", "Selected"),
    "layer.provider": ("Format", "Format"),
    "layer.mode_all": ("Toutes les entités", "All features"),
    "layer.mode_selected": ("Entités sélectionnées ({n})", "Selected features ({n})"),
    "layer.mode_expression": ("Entités filtrées par une expression", "Features matching an expression"),
    "layer.expression": ("Expression de filtre QGIS", "QGIS filter expression"),
    "layer.expression_invalid": ("Expression invalide : {msg}", "Invalid expression: {msg}"),
    "layer.preview": ("Aperçu des 50 premières entités", "Preview of the first 50 features"),
    "layer.none": ("Aucune couche vectorielle dans le projet. Ajoutez une couche (GeoPackage, Shapefile, GeoJSON, PostGIS…).",
                   "No vector layer in the project. Add a layer (GeoPackage, Shapefile, GeoJSON, PostGIS…)."),
    "geom.point": ("Point", "Point"),
    "geom.line": ("Ligne", "Line"),
    "geom.polygon": ("Polygone", "Polygon"),
    "geom.none": ("Sans géométrie", "No geometry"),
    "layer.multi": (" (multi)", " (multi)"),
    "layer.reprojection": ("Les coordonnées seront converties de {crs} vers WGS 84 (EPSG:4326), le système attendu par Kobo.",
                           "Coordinates will be converted from {crs} to WGS 84 (EPSG:4326), as Kobo expects."),

    # ------------------------------------------------------------------ correspondance
    "map.title": ("Correspondance des champs", "Field mapping"),
    "map.intro": ("Associez chaque question Kobo à un champ de la couche, à la géométrie ou à une valeur fixe. "
                  "Les propositions automatiques incertaines sont marquées « à confirmer ».",
                  "Link each Kobo question to a layer field, the geometry or a fixed value. "
                  "Uncertain automatic suggestions are marked \"to confirm\"."),
    "map.col.question": ("Question Kobo", "Kobo question"),
    "map.col.type": ("Type", "Type"),
    "map.col.source": ("Champ QGIS", "QGIS field"),
    "map.col.match": ("Correspondance", "Match"),
    "map.col.status": ("Statut", "Status"),
    "map.none": ("(non renseignée)", "(not filled)"),
    "map.geometry": ("◆ Géométrie de l'entité", "◆ Feature geometry"),
    "map.centroid": ("◆ Point intérieur de la géométrie", "◆ Point inside the geometry"),
    "map.constant": ("✎ Valeur fixe…", "✎ Fixed value…"),
    "map.constant_prompt": ("Valeur envoyée pour toutes les entités (question « {q} ») :",
                            "Value sent for every feature (question \"{q}\"):"),
    "map.auto": ("Proposer automatiquement", "Suggest automatically"),
    "map.confirm_all": ("Confirmer les propositions", "Confirm suggestions"),
    "map.clear": ("Tout effacer", "Clear all"),
    "map.save_tpl": ("Enregistrer comme modèle…", "Save as template…"),
    "map.load_tpl": ("Charger un modèle…", "Load template…"),
    "map.tpl_skipped": ("Modèle appliqué. Ignoré (absent du formulaire ou de la couche) : {items}",
                        "Template applied. Skipped (missing from form or layer): {items}"),
    "map.tpl_saved": ("Modèle enregistré : {path}", "Template saved: {path}"),
    "map.only_required": ("Afficher seulement les questions obligatoires", "Show required questions only"),
    "map.summary": ("{ok} prête(s) · {confirm} à confirmer · {problems} à corriger · {req} obligatoire(s) sans valeur",
                    "{ok} ready · {confirm} to confirm · {problems} to fix · {req} required without value"),
    "map.repeat_note": ("{n} question(s) dans des groupes répétés ne peuvent pas recevoir de valeur depuis une couche (une ligne = une soumission).",
                        "{n} question(s) inside repeat groups cannot be filled from a layer (one row = one submission)."),
    "map.standalone_hint": ("Choisissez une couche et un formulaire dans l'assistant d'envoi ; la correspondance s'affiche ici et peut être enregistrée comme modèle.",
                            "Pick a layer and a form in the export wizard; the mapping shows here and can be saved as a template."),
    "mstatus.ok": ("✓ prête", "✓ ready"),
    "mstatus.to_confirm": ("? à confirmer", "? to confirm"),
    "mstatus.type_warning": ("⚠ type à vérifier", "⚠ check type"),
    "mstatus.incompatible": ("✕ incompatible", "✕ incompatible"),
    "mstatus.ambiguous": ("⚠ ambiguë : à choisir", "⚠ ambiguous: choose"),
    "mstatus.unmapped": ("non renseignée", "not filled"),
    "mstatus.required_missing": ("✕ obligatoire sans valeur", "✕ required, no value"),

    # ------------------------------------------------------------------ export
    "exp.title": ("Envoyer des entités vers un formulaire Kobo", "Send features to a Kobo form"),
    "exp.note": ("Chaque entité devient une nouvelle soumission du formulaire choisi. Les questions du formulaire restent inchangées.",
                 "Each feature becomes a new submission of the chosen form. The form's questions stay unchanged."),
    "exp.valid": ("Valides", "Valid"),
    "exp.warnings": ("Avertissements", "Warnings"),
    "exp.dups": ("Déjà présentes", "Already present"),
    "exp.skipped": ("Ignorées (invalides)", "Skipped (invalid)"),
    "forms.repeat": (" (répétition)", " (repeat)"),
    "exp.step1": ("1. Couche", "1. Layer"),
    "exp.step2": ("2. Formulaire", "2. Form"),
    "exp.step3": ("3. Correspondance", "3. Mapping"),
    "exp.step4": ("4. Validation", "4. Validation"),
    "exp.step5": ("5. Aperçu", "5. Preview"),
    "exp.step6": ("6. Confirmation", "6. Confirmation"),
    "exp.step7": ("7. Rapport", "7. Report"),
    "exp.form_not_deployed": ("Ce formulaire n'est pas déployé : il ne peut pas recevoir de soumissions.",
                              "This form is not deployed: it cannot receive submissions."),
    "exp.form_inactive": ("Ce formulaire est archivé : Kobo refusera les nouvelles soumissions.",
                          "This form is archived: Kobo will refuse new submissions."),
    "exp.no_add_permission": ("Votre compte n'a pas le droit d'ajouter des soumissions à ce formulaire (permission « add_submissions »).",
                              "Your account cannot add submissions to this form (\"add_submissions\" permission)."),
    "exp.validating": ("Contrôle des entités…", "Checking features…"),
    "exp.val_summary": ("{total} entité(s) contrôlée(s) : {valid} valide(s), {invalid} invalide(s), {warn} avec avertissement.",
                        "{total} feature(s) checked: {valid} valid, {invalid} invalid, {warn} with warnings."),
    "exp.val_mapping_blocked": ("La correspondance contient des questions ambiguës ou incompatibles. Revenez à l'étape 3.",
                                "The mapping has ambiguous or incompatible questions. Go back to step 3."),
    "exp.val_none_valid": ("Aucune entité valide : rien ne peut être envoyé. Corrigez les données ou la correspondance.",
                           "No valid feature: nothing can be sent. Fix the data or the mapping."),
    "exp.col.fid": ("Entité", "Feature"),
    "exp.col.level": ("Niveau", "Level"),
    "exp.col.question": ("Question", "Question"),
    "exp.col.problem": ("Problème", "Problem"),
    "exp.col.value": ("Valeur", "Value"),
    "exp.col.advice": ("Conseil", "Advice"),
    "exp.save_issues": ("Exporter les problèmes (CSV)…", "Export issues (CSV)…"),
    "exp.only_errors": ("Erreurs seulement", "Errors only"),
    "exp.preview_intro": ("Les 20 premières soumissions valides, telles que Kobo les recevra.",
                          "The first 20 valid submissions, as Kobo will receive them."),
    "exp.confirm_text": ("Vous allez créer {n} soumission(s) dans le formulaire « {form} » sur {server}.\n"
                         "{invalid} entité(s) invalide(s) seront ignorée(s).",
                         "You are about to create {n} submission(s) in the form \"{form}\" on {server}.\n"
                         "{invalid} invalid feature(s) will be skipped."),
    "exp.dry_run": ("Essai à blanc : tout vérifier sans rien envoyer", "Dry run: check everything, send nothing"),
    "exp.write_back": ("Écrire l'identifiant Kobo (instanceID) dans le champ :", "Write the Kobo ID (instanceID) into field:"),
    "exp.write_back_note": ("La couche passe en mode édition ; enregistrez-la ensuite pour garder les identifiants.",
                            "The layer goes into edit mode; save it afterwards to keep the IDs."),
    "exp.send": ("Envoyer vers Kobo", "Send to Kobo"),
    "exp.run_dry": ("Lancer l'essai à blanc", "Run dry run"),
    "exp.sending": ("Envoi en cours… {done}/{total}", "Sending… {done}/{total}"),
    "exp.report_ok": ("{sent} soumission(s) créée(s), {dup} déjà présente(s), {failed} en échec, {skipped} ignorée(s). Durée : {s} s.",
                      "{sent} submission(s) created, {dup} already present, {failed} failed, {skipped} skipped. Duration: {s} s."),
    "exp.report_dry": ("Essai à blanc terminé : {sent} soumission(s) seraient créées, {skipped} ignorée(s). Rien n'a été envoyé.",
                       "Dry run finished: {sent} submission(s) would be created, {skipped} skipped. Nothing was sent."),
    "exp.stopped": ("L'envoi s'est arrêté : {reason} Les entités restantes sont gardées ; vous pourrez reprendre sans créer de doublon.",
                    "Sending stopped: {reason} Remaining features are kept; you can resume without creating duplicates."),
    "exp.resume_title": ("Envois interrompus", "Interrupted transfers"),
    "exp.resume_text": ("Un envoi vers « {form} » ({layer}) s'est arrêté avant la fin : {n} entité(s) restante(s). Reprendre ?",
                        "A transfer to \"{form}\" ({layer}) stopped before the end: {n} feature(s) left. Resume?"),
    "exp.resume": ("Reprendre un envoi interrompu…", "Resume an interrupted transfer…"),
    "exp.resume_none": ("Aucun envoi interrompu.", "No interrupted transfer."),
    "exp.resume_layer_missing": ("La couche « {layer} » n'est plus dans le projet. Rechargez-la puis recommencez.",
                                 "Layer \"{layer}\" is no longer in the project. Reload it and try again."),
    "exp.new": ("Nouvel envoi", "New transfer"),
    "exp.open_form": ("Voir les données dans Kobo", "View data in Kobo"),
    "exp.wrote_ids": ("{n} identifiant(s) écrit(s) dans le champ « {field} » (couche en mode édition).",
                      "{n} ID(s) written into field \"{field}\" (layer in edit mode)."),

    # ------------------------------------------------------------------ import
    "imp.title": ("Importer les soumissions d'un formulaire", "Import a form's submissions"),
    "imp.form": ("Formulaire", "Form"),
    "imp.filters": ("Filtres", "Filters"),
    "imp.all": ("Toutes les soumissions", "All submissions"),
    "imp.date_from": ("Soumises à partir du", "Submitted from"),
    "imp.date_to": ("jusqu'au", "to"),
    "imp.use_dates": ("Filtrer par date de soumission", "Filter by submission date"),
    "imp.use_ids": ("Seulement ces identifiants Kobo (_id) :", "Only these Kobo IDs (_id):"),
    "imp.ids_hint": ("ex. 120, 135-140", "e.g. 120, 135-140"),
    "imp.ids_invalid": ("Liste d'identifiants illisible : utilisez des nombres séparés par des virgules ou des plages 10-20.",
                        "Unreadable ID list: use numbers separated by commas or ranges like 10-20."),
    "imp.validation": ("Statut de validation", "Validation status"),
    "imp.val_any": ("Tous", "Any"),
    "imp.val_approved": ("Approuvées", "Approved"),
    "imp.val_not_approved": ("Non approuvées", "Not approved"),
    "imp.val_on_hold": ("En attente", "On hold"),
    "imp.max": ("Nombre maximal (0 = sans limite)", "Maximum count (0 = no limit)"),
    "imp.geometry": ("Géométrie de la couche", "Layer geometry"),
    "imp.geo_auto": ("Automatique (première question GPS)", "Automatic (first GPS question)"),
    "imp.geo_none": ("Sans géométrie (table)", "No geometry (table)"),
    "imp.geo_location": ("Position de soumission (_geolocation)", "Submission location (_geolocation)"),
    "imp.labels": ("Remplacer les codes des choix par leurs libellés", "Replace choice codes with labels"),
    "imp.media": ("Télécharger les pièces jointes (photos, fichiers)", "Download attachments (photos, files)"),
    "imp.output": ("GeoPackage de sortie", "Output GeoPackage"),
    "imp.layer_name": ("Nom de la couche", "Layer name"),
    "imp.add_to_project": ("Ajouter la couche au projet", "Add layer to project"),
    "imp.count_btn": ("Compter les soumissions", "Count submissions"),
    "imp.count_result": ("{n} soumission(s) correspondent aux filtres.", "{n} submission(s) match the filters."),
    "imp.run": ("Importer", "Import"),
    "imp.running": ("Import en cours…", "Importing…"),
    "imp.done": ("{n} soumission(s) importée(s) dans « {layer} » ({path}). Durée : {s} s.",
                 "{n} submission(s) imported into \"{layer}\" ({path}). Duration: {s} s."),
    "imp.media_done": ("Pièces jointes : {ok} téléchargée(s), {failed} en échec.", "Attachments: {ok} downloaded, {failed} failed."),
    "imp.warn.value_not_converted": ("{n} valeur(s) non conformes au type de la question (laissées vides).",
                                     "{n} value(s) did not match the question type (left empty)."),
    "imp.warn.geometry_unreadable": ("{n} coordonnée(s) illisible(s).", "{n} unreadable coordinate(s)."),
    "imp.warn.geometry_missing": ("{n} soumission(s) sans position : entités sans géométrie.",
                                  "{n} submission(s) without location: features without geometry."),
    "imp.overwrite": ("La couche « {layer} » existe déjà dans ce GeoPackage. La remplacer ?",
                      "Layer \"{layer}\" already exists in this GeoPackage. Replace it?"),
    "imp.layer_open_edit": ("La couche « {layer} » est en cours de modification dans QGIS. Enregistrez ou annulez les modifications d'abord.",
                            "Layer \"{layer}\" is being edited in QGIS. Save or discard the edits first."),
    "imp.no_path": ("Choisissez le fichier GeoPackage de sortie.", "Choose the output GeoPackage file."),

    # ------------------------------------------------------------------ synchronisation
    "sync.title": ("Synchroniser une couche importée", "Synchronize an imported layer"),
    "sync.intro": ("La synchronisation compare une couche importée par KoboConnector avec les soumissions actuelles du formulaire. "
                   "Rien n'est modifié avant votre confirmation.",
                   "Synchronization compares a layer imported by KoboConnector with the form's current submissions. "
                   "Nothing changes before you confirm."),
    "sync.layer": ("Couche synchronisable", "Synchronizable layer"),
    "sync.no_layer": ("Aucune couche du projet ne provient d'un import KoboConnector. Importez d'abord un formulaire.",
                      "No project layer comes from a KoboConnector import. Import a form first."),
    "sync.analyze": ("Comparer avec Kobo", "Compare with Kobo"),
    "sync.analyzing": ("Comparaison en cours…", "Comparing…"),
    "sync.apply": ("Appliquer", "Apply"),
    "sync.cat.new": ("Nouvelles soumissions à ajouter", "New submissions to add"),
    "sync.cat.remote_changed": ("Modifiées dans Kobo (à mettre à jour ici)", "Changed in Kobo (to update here)"),
    "sync.cat.local_changed": ("Modifiées dans QGIS seulement", "Changed in QGIS only"),
    "sync.cat.conflict": ("Modifiées des deux côtés (conflits)", "Changed on both sides (conflicts)"),
    "sync.cat.deleted_remote": ("Absentes de Kobo (supprimées ?)", "Missing from Kobo (deleted?)"),
    "sync.cat.unchanged": ("Identiques", "Unchanged"),
    "sync.cat.duplicates_local": ("Identifiants Kobo en double dans la couche", "Duplicate Kobo IDs in the layer"),
    "sync.opt_remote": ("Mettre à jour les entités modifiées dans Kobo", "Update features changed in Kobo"),
    "sync.opt_push": ("Envoyer vers Kobo les modifications faites dans QGIS", "Send changes made in QGIS to Kobo"),
    "sync.opt_push_note": ("Seules les valeurs simples et la position GPS sont envoyées (modification de soumissions existantes). "
                           "Les groupes répétés, pièces jointes et suppressions ne le sont pas.",
                           "Only simple values and the GPS location are sent (editing existing submissions). "
                           "Repeat groups, attachments and deletions are not."),
    "sync.conflicts": ("Conflits : choisissez la version à garder", "Conflicts: choose which version to keep"),
    "sync.c.keep": ("Garder la version QGIS (décider plus tard)", "Keep QGIS version (decide later)"),
    "sync.c.remote": ("Prendre la version Kobo", "Take Kobo version"),
    "sync.c.push": ("Envoyer la version QGIS vers Kobo", "Send QGIS version to Kobo"),
    "sync.confirm": ("Confirmer la synchronisation :\n{lines}", "Confirm synchronization:\n{lines}"),
    "sync.line.insert": ("• {n} entité(s) ajoutée(s)", "• {n} feature(s) added"),
    "sync.line.update": ("• {n} entité(s) remplacée(s) par la version Kobo", "• {n} feature(s) replaced by the Kobo version"),
    "sync.line.push": ("• {n} soumission(s) modifiée(s) dans Kobo", "• {n} submission(s) edited in Kobo"),
    "sync.line.flag": ("• {n} entité(s) marquée(s) « supprimée côté Kobo » (rien n'est effacé)",
                       "• {n} feature(s) flagged \"deleted in Kobo\" (nothing is erased)"),
    "sync.nothing": ("Tout est à jour : aucune différence avec Kobo.", "Everything is up to date: no difference with Kobo."),
    "sync.done": ("Synchronisation terminée : {ins} ajout(s), {upd} mise(s) à jour, {push} envoi(s), {flag} signalement(s), {kept} conservée(s).",
                  "Synchronization finished: {ins} added, {upd} updated, {push} sent, {flag} flagged, {kept} kept."),
    "sync.schedule": ("Synchronisation automatique pendant la session QGIS", "Automatic synchronization during the QGIS session"),
    "sync.every": ("toutes les", "every"),
    "sync.minutes": ("minutes", "minutes"),
    "sync.schedule_note": ("En automatique, seules les nouvelles soumissions sont ajoutées. Les mises à jour et conflits attendent votre confirmation.",
                           "In automatic mode, only new submissions are added. Updates and conflicts wait for your confirmation."),
    "sync.auto_done": ("KoboConnector : {n} nouvelle(s) soumission(s) ajoutée(s) à « {layer} ».",
                       "KoboConnector: {n} new submission(s) added to \"{layer}\"."),
    "sync.auto_pending": ("KoboConnector : {n} changement(s) attendent votre confirmation pour « {layer} ».",
                          "KoboConnector: {n} change(s) are waiting for your confirmation for \"{layer}\"."),
    "sync.history": ("Historique des synchronisations", "Synchronization history"),
    "sync.last": ("Dernière synchronisation : {when}", "Last synchronization: {when}"),

    # ------------------------------------------------------------------ rapports
    "rep.title": ("Historique et rapports", "History and reports"),
    "rep.col.time": ("Date", "Date"),
    "rep.col.kind": ("Opération", "Operation"),
    "rep.col.form": ("Formulaire", "Form"),
    "rep.col.layer": ("Couche", "Layer"),
    "rep.col.result": ("Résultat", "Result"),
    "rep.col.details": ("Détails", "Details"),
    "rep.col.duration": ("Durée", "Duration"),
    "rep.export_csv": ("Exporter en CSV…", "Export to CSV…"),
    "rep.export_xlsx": ("Exporter en Excel…", "Export to Excel…"),
    "rep.clear": ("Vider l'historique", "Clear history"),
    "rep.clear_confirm": ("Vider l'historique des opérations ? (une copie .old est gardée)",
                          "Clear the operations history? (an .old copy is kept)"),
    "rep.saved": ("Rapport enregistré : {path}", "Report saved: {path}"),
    "rep.kind.export": ("Envoi", "Export"),
    "rep.kind.import": ("Import", "Import"),
    "rep.kind.sync": ("Synchronisation", "Synchronization"),
    "rep.kind.connect": ("Connexion", "Connection"),
    "rep.kind.validate": ("Validation", "Validation"),
    "rep.ok": ("réussi", "succeeded"),
    "rep.fail": ("échec", "failed"),
    "rep.dry": ("essai à blanc", "dry run"),
    "rep.totals": ("{ops} opération(s) · {sent} soumission(s) envoyée(s) · {imp} importée(s) · {err} erreur(s)",
                   "{ops} operation(s) · {sent} submission(s) sent · {imp} imported · {err} error(s)"),

    # ------------------------------------------------------------------ paramètres
    "set.title": ("Paramètres", "Settings"),
    "set.language": ("Langue de l'interface", "Interface language"),
    "set.lang_auto": ("Celle de QGIS", "Same as QGIS"),
    "set.lang_restart": ("La langue change à la prochaine ouverture de la fenêtre.", "The language changes next time the window opens."),
    "set.paths": ("Dossiers", "Folders"),
    "set.export_dir": ("Dossier par défaut des GeoPackage importés", "Default folder for imported GeoPackages"),
    "set.reports_dir": ("Dossier des rapports", "Reports folder"),
    "set.network": ("Réseau", "Network"),
    "set.timeout": ("Délai d'attente des requêtes (s)", "Request timeout (s)"),
    "set.page_size": ("Soumissions par page lors des imports", "Submissions per page when importing"),
    "set.delay": ("Pause entre deux envois (ms)", "Pause between two submissions (ms)"),
    "set.display": ("Affichage", "Display"),
    "set.form_language": ("Langue des libellés de formulaire", "Form label language"),
    "set.form_lang_default": ("Langue par défaut du formulaire", "Form default language"),
    "set.sync": ("Synchronisation", "Synchronization"),
    "set.credentials": ("Identifiants", "Credentials"),
    "set.forget_all": ("Supprimer tous les comptes et jetons enregistrés", "Delete all saved accounts and tokens"),
    "set.forget_confirm": ("Supprimer tous les comptes KoboConnector et leurs jetons du gestionnaire d'authentification QGIS ?",
                           "Delete all KoboConnector accounts and their tokens from the QGIS authentication manager?"),
    "set.forgotten": ("Comptes et jetons supprimés.", "Accounts and tokens deleted."),
    "set.saved": ("Paramètres enregistrés.", "Settings saved."),
    "set.check_constraints": ("Vérifier les contraintes XLSForm avant l'envoi", "Check XLSForm constraints before sending"),
    "set.data_dir": ("Dossier des données du plugin (historique, journaux d'envoi, modèles) : {path}",
                     "Plugin data folder (history, transfer journals, templates): {path}"),

    # ------------------------------------------------------------------ à propos
    "about.text": ("<h2>KoboConnector {version}</h2><p><b>Connect. Transfer. Synchronize.</b></p>"
                   "<p>Extension QGIS pour échanger des données entre QGIS et KoboToolbox : import des soumissions dans un GeoPackage, "
                   "envoi d'entités comme nouvelles soumissions, synchronisation avec détection des conflits.</p>"
                   "<p>Éditeur et développeur : Allaye GUINDO</p>"
                   "<p>KoboToolbox est un service de la Kobo Organization. KoboConnector est un outil indépendant : "
                   "Kobo ne l'édite pas et ne le soutient pas.</p>",
                   "<h2>KoboConnector {version}</h2><p><b>Connect. Transfer. Synchronize.</b></p>"
                   "<p>QGIS plugin to exchange data between QGIS and KoboToolbox: import submissions into a GeoPackage, "
                   "send features as new submissions, synchronize with conflict detection.</p>"
                   "<p>Publisher and developer: Allaye GUINDO</p>"
                   "<p>KoboToolbox is a service of the Kobo Organization. KoboConnector is an independent tool: "
                   "Kobo does not publish or endorse it.</p>"),
    "about.docs": ("Guide d'utilisation", "User guide"),
    "about.log": ("Voir le journal KoboConnector", "Open the KoboConnector log"),

    # ------------------------------------------------------------------ erreurs (KoboError.code)
    "error.auth": ("Le serveur refuse cette clé API. Copiez-la de nouveau dans KoboToolbox (Paramètres du compte › Sécurité) et vérifiez l'adresse du serveur.",
                   "The server rejects this API key. Copy it again from KoboToolbox (Account settings › Security) and check the server address."),
    "error.forbidden": ("Votre compte n'a pas accès à ce formulaire pour cette opération. Demandez au propriétaire de le partager avec vous.",
                        "Your account does not have access to this form for this operation. Ask the owner to share it with you."),
    "error.not_found": ("Élément introuvable sur le serveur. Le formulaire a peut-être été supprimé, ou l'adresse du serveur est erronée.",
                        "Item not found on the server. The form may have been deleted, or the server address is wrong."),
    "error.bad_request": ("Le serveur a refusé ces données. Vérifiez la correspondance des champs et les formats attendus par le formulaire.",
                          "The server refused this data. Check the field mapping and the formats the form expects."),
    "error.duplicate": ("Cette soumission est déjà sur le serveur.", "This submission is already on the server."),
    "error.conflict": ("Une soumission porte déjà cet identifiant avec un contenu différent : les données ont changé depuis l'envoi précédent.",
                       "A submission already uses this ID with different content: the data changed since the previous transfer."),
    "error.server": ("Le serveur KoboToolbox a renvoyé une erreur. Réessayez dans quelques minutes.",
                     "The KoboToolbox server returned an error. Try again in a few minutes."),
    "error.timeout": ("Le serveur met trop de temps à répondre. Vérifiez votre connexion Internet ou augmentez le délai dans les Paramètres.",
                      "The server is taking too long to answer. Check your Internet connection or increase the timeout in Settings."),
    "error.network": ("Impossible de joindre le serveur. Vérifiez votre connexion Internet et l'adresse du serveur.",
                      "Cannot reach the server. Check your Internet connection and the server address."),
    "error.insecure": ("Adresse refusée : les échanges avec Kobo doivent passer par HTTPS.",
                       "Address refused: exchanges with Kobo must use HTTPS."),
    "error.cancelled": ("Opération annulée.", "Operation cancelled."),
    "error.invalid_response": ("Le serveur a renvoyé une réponse inattendue. Vérifiez l'adresse : est-ce bien un serveur KoboToolbox ?",
                               "The server sent an unexpected answer. Check the address: is it really a KoboToolbox server?"),
    "error.not_deployed": ("Ce formulaire n'est pas déployé.", "This form is not deployed."),
    "error.no_sync_meta": ("Cette couche n'a pas été importée par KoboConnector : impossible de la synchroniser.",
                           "This layer was not imported by KoboConnector: it cannot be synchronized."),
    "error.io": ("Le fichier n'a pas pu être écrit : {detail}", "The file could not be written: {detail}"),
    "error.unexpected": ("Erreur inattendue : {detail}. Le détail est dans le journal KoboConnector.",
                         "Unexpected error: {detail}. Details are in the KoboConnector log."),

    # ------------------------------------------------------------------ problèmes de validation
    "issue.required": ("Question obligatoire sans valeur.", "Required question without a value."),
    "issue.required_conditional": ("Question obligatoire seulement sous condition : valeur vide acceptée si la condition n'est pas remplie.",
                                   "Required only under a condition: empty value accepted if the condition is not met."),
    "issue.constraint": ("La valeur ne respecte pas la contrainte du formulaire.", "The value breaks the form constraint."),
    "issue.constraint_not_checked": ("Contrainte trop complexe pour être vérifiée ici : contrôlez la valeur vous-même.",
                                     "Constraint too complex to check here: check the value yourself."),
    "issue.not_integer": ("Nombre entier attendu.", "Whole number expected."),
    "issue.not_number": ("Nombre attendu (point ou virgule décimale).", "Number expected (decimal point or comma)."),
    "issue.not_date": ("Date attendue (AAAA-MM-JJ ou JJ/MM/AAAA).", "Date expected (YYYY-MM-DD or DD/MM/YYYY)."),
    "issue.not_time": ("Heure attendue (HH:MM).", "Time expected (HH:MM)."),
    "issue.not_datetime": ("Date et heure attendues.", "Date and time expected."),
    "issue.unknown_choice": ("Valeur absente de la liste de choix.", "Value not in the choice list."),
    "issue.bad_coordinates": ("Coordonnées illisibles.", "Unreadable coordinates."),
    "issue.coordinates_out_of_range": ("Coordonnées hors des limites de latitude/longitude : la couche est-elle dans le bon système de coordonnées ?",
                                       "Coordinates outside latitude/longitude limits: is the layer in the right coordinate system?"),
    "issue.too_few_vertices": ("Pas assez de sommets pour cette forme.", "Not enough vertices for this shape."),
    "issue.invalid_geometry": ("Géométrie invalide (auto-intersection…) : envoyée telle quelle.", "Invalid geometry (self-intersection…): sent as is."),
    "issue.multipart_first_only": ("Géométrie en plusieurs parties : seule la première est envoyée.", "Multi-part geometry: only the first part is sent."),
    "issue.holes_dropped": ("Les trous du polygone ne sont pas transmis (Kobo ne les gère pas).", "Polygon holes are not sent (Kobo does not support them)."),
    "issue.geometry_type_mismatch": ("Type de géométrie incompatible avec la question.", "Geometry type incompatible with the question."),
    "issue.mapping_incompatible": ("Correspondance incompatible.", "Incompatible mapping."),
    "issue.mapping_ambiguous": ("Correspondance ambiguë : choisissez le champ.", "Ambiguous mapping: choose the field."),
    "advice.required": ("Remplissez le champ dans la couche ou associez une valeur fixe.", "Fill the field in the layer or set a fixed value."),
    "advice.constraint": ("Règle : {hint}", "Rule: {hint}"),
    "advice.unknown_choice": ("Choix possibles : {hint}", "Allowed choices: {hint}"),
    "advice.not_integer": ("Arrondi possible : {hint}", "Possible rounding: {hint}"),
    "advice.coordinates_out_of_range": ("Vérifiez le SCR de la couche dans ses propriétés.", "Check the layer CRS in its properties."),
    "level.error": ("Erreur", "Error"),
    "level.warning": ("Avertissement", "Warning"),
}


def set_language(lang: str) -> None:
    global _LANG
    _LANG = "en" if (lang or "").lower().startswith("en") else "fr"


def language() -> str:
    return _LANG


def detect_language(setting: str = "auto") -> str:
    if setting in ("fr", "en"):
        return setting
    try:
        from qgis.core import QgsSettings
        loc = QgsSettings().value("locale/userLocale", "") or ""
        if not loc:
            from qgis.PyQt.QtCore import QLocale
            loc = QLocale.system().name()
    except Exception:
        loc = "fr"
    return "fr" if str(loc).lower().startswith("fr") else "en"


def tr(key: str, **kw) -> str:
    pair = T.get(key)
    if pair is None:
        return key
    text = pair[0] if _LANG == "fr" else pair[1]
    if kw:
        try:
            return text.format(**kw)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def error_text(exc) -> str:
    """Message lisible pour une exception (KoboError ou autre)."""
    code = getattr(exc, "code", None)
    if code and f"error.{code}" in T:
        return tr(f"error.{code}")
    if isinstance(exc, (IOError, OSError)):
        return tr("error.io", detail=str(exc))
    if isinstance(exc, ValueError) and str(exc) == "no_sync_meta":
        return tr("error.no_sync_meta")
    return tr("error.unexpected", detail=f"{type(exc).__name__}: {exc}"[:200])
