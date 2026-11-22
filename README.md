# MELODI Search

Module de moteur de recherche unifié style Google pour **MELODI ERP**, entièrement découplé via hooks, avec champs personnalisés (`JSONB`) et filtrage dynamique par facettes.

## Fonctionnalités
- **Découplage total** : aucune dépendance vers les modules métiers (`register_source`, `index_document`, `remove_document`, `collect_documents`, `filter_results`).
- **Champs personnalisés & facettes** : `select`, `number_range`, `date_range`, `boolean`, `text` stockés en `JSONB` avec index `GIN`.
- **Pertinence PostgreSQL** : `tsvector` pondéré (`setweight` A/B/C/D), `ts_rank`, extraits surlignés `ts_headline`.
- **SPA MelodiJS** : TypeScript + SCSS + Design System MELODI.

## Données de démonstration
```bash
venv/bin/python -m modules.melodi_search.seed
```
