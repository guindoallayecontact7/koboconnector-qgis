# KoboConnector : référence de l'API Python

Version 1.2.0. Les modules de `koboconnector.core` et `koboconnector.utils.converters` n'utilisent pas QGIS et peuvent servir dans un script. Les modules `gis`, `operations` et `workers` demandent une session QGIS.

Exemple, depuis la console Python de QGIS :

```python
from koboconnector.core.api_client import KoboClient
from koboconnector.core.asset_manager import parse_form
from koboconnector import operations as O

client = KoboClient("https://kf.kobotoolbox.org", token)   # token lu ailleurs, jamais écrit en dur
form = parse_form(client.get_asset("aXXXXXXXXXXXXXXXXXXXX"))
print(form.name, len(form.questions))
res = O.do_import(client, "aXXXXXXXXXXXXXXXXXXXX", r"C:\data\kobo.gpkg", "enquete")
print(res.count, res.geom_kind)
```

## core.errors

`KoboError(code, detail="", status=None)` : seule exception levée par le client. `code` vaut l'une des constantes `AUTH`, `FORBIDDEN`, `NOT_FOUND`, `BAD_REQUEST`, `DUPLICATE`, `CONFLICT`, `SERVER`, `TIMEOUT`, `NETWORK`, `INSECURE`, `CANCELLED`, `INVALID_RESPONSE`, `NOT_DEPLOYED`.

`code_for_status(status) -> str` : code d'erreur pour un statut HTTP.

## core.servers

- `PRESETS` : serveurs `global` et `eu`, avec leurs adresses KPI et KoboCAT.
- `normalize_url(url, allow_http=False) -> str` : retire la barre finale, refuse `http://` sauf `localhost`.
- `guess_kc_url(kf_url) -> str` : `kf.` → `kc.`, `eu.` → `kc-eu.`.
- `kc_url_from_links(links) -> str` : adresse KoboCAT trouvée dans `deployment__data_download_links`.

## core.security

- `mask_token(token) -> str` et `redact(text) -> str`.
- `MemorySecretStore`, `QgsAuthSecretStore` : `get(ref)`, `set(ref, name, url, token) -> ref`, `delete(ref)`.

## core.api_client.KoboClient

```python
KoboClient(server_url, token, kc_url=None, timeout=60.0, retries=3, session=None,
           allow_http=False, sleep=time.sleep, cancelled=lambda: False, version="")
```

| Méthode | Rôle |
|---|---|
| `request(method, path, *, params=None, json_body=None, base=None, …)` | requête brute avec reprises et conversion des erreurs |
| `get_json(path, params=None, base=None)` | GET et décodage JSON |
| `paginate(path, params=None, page_size=300, max_items=None)` | itère une liste `count/next/results` |
| `me()`, `test_connection()` | profil de l'utilisateur ; `test_connection()` renvoie un résumé (nom, serveur, nombre de formulaires) |
| `list_assets(page_size=200)` | formulaires (`asset_type:survey`), du plus récent au plus ancien |
| `get_asset(uid)` | détail d'un formulaire |
| `discover_kc_url(asset)` | met à jour `kc_url` depuis le formulaire |
| `user_permissions(asset, username)` (statique) | ensemble des droits de l'utilisateur sur le formulaire |
| `count_submissions(uid, query=None)` | nombre de soumissions |
| `iter_submissions(uid, query=None, fields=None, page_size=300, max_items=None)` | soumissions triées par `_id` |
| `submit(id_string, submission, owner=None)` | crée une soumission ; renvoie `{"status": "created" \| "duplicate", …}` |
| `bulk_update(uid, submission_ids, data)` | modifie des soumissions existantes |
| `download(url, dest_path)` | télécharge une pièce jointe |

## core.asset_manager

- `parse_form(asset, preferred_language=None) -> FormSchema`.
- `deployed_xform_id(asset) -> str` : identifiant du XForm déployé (uid de l'asset sur KoboToolbox).
- `FormSchema` : `uid`, `name`, `id_string` (id du XForm déployé, attendu à l'envoi), `version`, `questions`, `languages`, `formhub_uuid` ; méthodes `by_name()`, `by_xpath()`, `exportable()`, `geo_questions()`, `repeat_questions()`.
- `Question` : `name`, `xpath`, `type`, `label`, `required`, `constraint`, `constraint_message`, `relevant`, `hint`, `default`, `list_name`, `choices`, `in_repeat`, `parameters`.
- `AssetSummary.from_api(asset)` : résumé pour la liste des formulaires.

## core.mapping_engine

- `LayerField(name, family, alias="")`.
- `Mapping(form, fields, geom_kind)` avec `auto_map()`, `set_field()`, `set_geometry()`, `set_constant()`, `clear()`, `confirm()`, `refresh_required()`, `active()`, `problems()`, `blocking()`, `to_template()`, `apply_template()`.
- `save_template(path, mapping, layer_name="")`, `load_template(path)`.
- Statuts : `ok`, `to_confirm`, `type_warning`, `incompatible`, `ambiguous`, `unmapped`, `required_missing`.

## core.validation

- `FeatureRecord(fid, attributes, geometry)` et `GeometryInfo`.
- `validate(records, mapping, check_constraints=True) -> ValidationReport` ; le rapport donne `total`, `valid_count`, `invalid_count`, `warning_count`, `can_send`, `results`.
- `build_submission(values, instance_id, version="", extra_meta=None, formhub_uuid="") -> dict`.

## core.constraints

`evaluate(expr, current, values) -> bool`. Lève `Unsupported` pour une construction non prise en charge. Fonctions prises en charge : `.`, `${question}`, comparaisons, `+ - * div mod`, `and`, `or`, `not()`, `regex()`, `string-length()`, `selected()`, `count-selected()`, `today()`, `number()`, `string()`, `date()`, `true()`, `false()`.

## core.export_engine

- `instance_id_for(job_id, fid) -> str` : `uuid:` + UUID5 stable.
- `ExportJournal.create(folder, form_uid, id_string, version, owner, layer_name, layer_source, fids, persist=True)`, `ExportJournal.load(path)`, `ExportJournal.unfinished(folder)`.
- `run_export(client, report, journal, *, dry_run=False, delay_s=0.0, progress=…, cancelled=…, log=…) -> ExportResult`.

## core.import_engine

- `ImportOptions(geometry="auto", include_unknown=True, label_values=False, keep_repeats_json=True)`.
- `flatten(form, submissions, options) -> ImportTable` (colonnes, lignes, pièces jointes, avertissements).
- `build_query(date_from=None, date_to=None, ids=None, min_id=None, validation=None) -> dict | None`.
- `parse_id_list("120, 135-140") -> [120, 135, 136, …]`.
- `submission_hash(sub)`, `local_hash(values, columns, wkt)`.

## core.synchronization

- `make_plan(remote_hashes, local_states) -> SyncPlan` (`new`, `remote_changed`, `local_changed`, `conflicts`, `deleted_remote`, `unchanged`, `duplicates_local`).
- `resolve(plan, choices=None, push_local_changes=False, apply_remote_changes=True) -> dict` d'actions.
- `scheduled_actions(plan)` : actions de la synchronisation automatique (nouvelles soumissions seulement).

## core.history

`History(folder)` : `add(kind, *, account, form, layer, ok, …)`, `entries(limit=None)`, `clear()`, `totals()`. Fonctions `export_csv(entries, path)`, `export_xlsx(entries, path)`, `export_issues_csv(rows, path)`.

## core.authentication.AccountManager

`accounts()`, `get(id)`, `active()`, `set_active(id)`, `save_account(name, server_key, server_url, token, kc_url="", username="", remember=True, account_id=None)`, `delete_account(id)`, `token(acc)`, `has_token(acc)`, `client(acc, **kwargs)`, `disconnect(id=None)`, `is_connected(id)`.

## core.privacy

- `classify_field(name, qtype="", media=False) -> str` : raison de retirer le champ par défaut (`personal`, `agent`, `media`, `location`, `technical`) ou chaîne vide.
- `PrivacySettings(exclude, mode, distance_m, min_count)` : `mode` vaut `exact`, `grid`, `jitter` ou `aggregate`.
- `protect_point(lon, lat, settings, rng=None) -> (lon, lat)` : position publiée d'un point.
- `aggregate(points, cell_m, min_count) -> (cells, dropped)` : comptage par maille ; `dropped` est le nombre de points des mailles retirées.

## core.webmap

- `build_html(title, layers, note="", basemap=True, texts=None, generated="", lang="fr") -> str` : page HTML complète. Format des couches dans la docstring.
- `daily_counts(dates) -> [(jour, nombre, cumul)]`.

## operations (QGIS requis)

- `do_import(client, uid, path, layer_name, *, options, query, max_items, with_media, language, account_id, progress, cancelled, page_size) -> ImportResult`.
- `sync_analyze(client, path, layer_name, progress, cancelled) -> SyncAnalysis`.
- `sync_apply(client, analysis, actions, progress, cancelled) -> SyncResult`.

## utils.converters

`convert_value(question, value)`, `to_integer`, `to_decimal`, `to_date`, `to_time`, `to_datetime`, `match_choice`, `to_select_multiple`, `point_to_geopoint(lon, lat, alt=0, acc=0)`, `line_to_geotrace(coords)`, `ring_to_geoshape(coords)`, `parse_geo(text)`. Une valeur non convertible lève `ConversionError(code, value, hint)`.
