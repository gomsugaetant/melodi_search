from __future__ import annotations

import re
from typing import Any
from sqlalchemy import select, delete, func, text, and_, or_, cast, String, literal_column
from sqlalchemy.dialects.postgresql import insert as pg_insert
from core.db.repository import Repository
from modules.melodi_search.config import SearchConfig, SearchTables
from modules.melodi_search.models.search_model import SearchDocumentModel, SearchSourceModel

_VALID_KEY_RE = re.compile(r"^[a-zA-Z0-9_]+$")


def sanitize_field_key(key: str) -> str | None:
    """Valide qu'une clé d'attribut personnalisé ne contient que des caractères sûrs."""
    if isinstance(key, str) and _VALID_KEY_RE.match(key):
        return key
    return None


class SearchRepository(Repository):
    """Accès PostgreSQL pour l'indexation, le filtrage dynamique JSONB et la recherche FTS."""

    async def ensure_indexes(self) -> None:
        """Crée les index GIN PostgreSQL (FTS et JSONB) s'ils n'existent pas."""
        async with self.get_session() as session:
            bind = session.get_bind()
            dialect = getattr(getattr(bind, "dialect", None), "name", "")
            if dialect != "postgresql":
                return
            await session.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS idx_{SearchTables.DOCUMENTS}_attrs_gin "
                    f"ON {SearchTables.DOCUMENTS} USING GIN (attributes jsonb_path_ops);"
                )
            )
            await session.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS idx_{SearchTables.DOCUMENTS}_fts_gin "
                    f"ON {SearchTables.DOCUMENTS} USING GIN ("
                    f"to_tsvector('{SearchConfig.FTS_LANGUAGE}', "
                    f"coalesce(title, '') || ' ' || coalesce(keywords, '') || ' ' || "
                    f"coalesce(subtitle, '') || ' ' || coalesce(content, '')"
                    f"));"
                )
            )
            await session.commit()

    async def upsert_source(self, data: dict[str, Any]) -> SearchSourceModel:
        """Enregistre ou met à jour la définition d'une source et ses champs filtrables."""
        module = str(data["module"])
        entity_type = str(data["entity_type"])
        source_key = f"{module}:{entity_type}"
        fields_schema = self._normalize_fields_schema(data.get("fields") or data.get("fields_schema") or [])

        async with self.get_session() as session:
            stmt = select(SearchSourceModel).filter_by(source_key=source_key)
            res = await session.execute(stmt)
            src = res.scalars().first()
            if src:
                src.label = str(data.get("label") or src.label)
                src.icon = str(data.get("icon") or src.icon or "description")
                src.fields_schema = fields_schema
                src.is_active = bool(data.get("is_active", True))
            else:
                src = SearchSourceModel(
                    source_key=source_key,
                    module=module,
                    entity_type=entity_type,
                    label=str(data.get("label") or entity_type),
                    icon=str(data.get("icon") or "description"),
                    fields_schema=fields_schema,
                    is_active=bool(data.get("is_active", True)),
                )
                session.add(src)
            await session.commit()
            await session.refresh(src)
            return src

    @staticmethod
    def _normalize_fields_schema(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for f in fields:
            if not isinstance(f, dict):
                continue
            key = sanitize_field_key(str(f.get("key", "")))
            ftype = str(f.get("type", "text"))
            if not key or ftype not in SearchConfig.SUPPORTED_FIELD_TYPES:
                continue
            normalized.append(
                {
                    "key": key,
                    "label": str(f.get("label") or key),
                    "type": ftype,
                    "facet": bool(f.get("facet", ftype == "select")),
                    "unit": f.get("unit"),
                    "options": f.get("options") if isinstance(f.get("options"), list) else None,
                }
            )
        return normalized

    async def get_sources(self, active_only: bool = True) -> list[dict[str, Any]]:
        """Retourne toutes les sources enregistrées avec leurs champs personnalisés."""
        async with self.get_session() as session:
            stmt = select(SearchSourceModel).order_by(SearchSourceModel.label)
            if active_only:
                stmt = stmt.filter_by(is_active=True)
            res = await session.execute(stmt)
            rows = res.scalars().all()
            return [
                {
                    "source_key": r.source_key,
                    "module": r.module,
                    "entity_type": r.entity_type,
                    "label": r.label,
                    "icon": r.icon,
                    "fields": r.fields_schema or [],
                }
                for r in rows
            ]

    async def upsert_document(self, data: dict[str, Any]) -> str:
        """Insère ou met à jour un document dans l'index."""
        doc = self._prepare_doc_dict(data)
        async with self.get_session() as session:
            bind = session.get_bind()
            dialect = getattr(getattr(bind, "dialect", None), "name", "")
            if dialect == "postgresql":
                stmt = pg_insert(SearchDocumentModel).values(**doc)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["doc_id"],
                    set_={k: v for k, v in doc.items() if k != "doc_id"},
                )
                await session.execute(stmt)
            else:
                existing = (
                    await session.execute(select(SearchDocumentModel).filter_by(doc_id=doc["doc_id"]))
                ).scalars().first()
                if existing:
                    for k, v in doc.items():
                        if k != "doc_id":
                            setattr(existing, k, v)
                else:
                    session.add(SearchDocumentModel(**doc))
            await session.commit()
        return doc["doc_id"]

    async def bulk_upsert_documents(self, docs: list[dict[str, Any]]) -> int:
        """Indexe un lot de documents en une transaction."""
        if not docs:
            return 0
        prepared = [self._prepare_doc_dict(d) for d in docs]
        async with self.get_session() as session:
            bind = session.get_bind()
            dialect = getattr(getattr(bind, "dialect", None), "name", "")
            if dialect == "postgresql":
                stmt = pg_insert(SearchDocumentModel).values(prepared)
                update_cols = {
                    c.name: stmt.excluded[c.name]
                    for c in SearchDocumentModel.__table__.columns
                    if c.name not in ("doc_id", "updated_at")
                }
                update_cols["updated_at"] = func.now()
                stmt = stmt.on_conflict_do_update(index_elements=["doc_id"], set_=update_cols)
                await session.execute(stmt)
            else:
                for doc in prepared:
                    existing = (
                        await session.execute(select(SearchDocumentModel).filter_by(doc_id=doc["doc_id"]))
                    ).scalars().first()
                    if existing:
                        for k, v in doc.items():
                            if k != "doc_id":
                                setattr(existing, k, v)
                    else:
                        session.add(SearchDocumentModel(**doc))
            await session.commit()
        return len(prepared)

    @staticmethod
    def _prepare_doc_dict(data: dict[str, Any]) -> dict[str, Any]:
        module = str(data["module"])
        entity_type = str(data["entity_type"])
        entity_id = str(data["entity_id"])
        doc_id = f"{module}:{entity_type}:{entity_id}"

        raw_attrs = data.get("attributes") or {}
        attrs = {k: v for k, v in raw_attrs.items() if sanitize_field_key(str(k))} if isinstance(raw_attrs, dict) else {}
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}

        return {
            "doc_id": doc_id,
            "module": module,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "title": str(data.get("title") or entity_id)[:500],
            "subtitle": str(data["subtitle"])[:500] if data.get("subtitle") else None,
            "content": str(data["content"]) if data.get("content") is not None else None,
            "keywords": str(data["keywords"]) if data.get("keywords") is not None else None,
            "url": str(data.get("url") or "#")[:500],
            "attributes": attrs,
            "metadata_json": meta,
            "required_permission": str(data["required_permission"]) if data.get("required_permission") else None,
            "is_active": bool(data.get("is_active", True)),
        }

    async def delete_document(self, module: str, entity_type: str, entity_id: str) -> bool:
        doc_id = f"{module}:{entity_type}:{entity_id}"
        async with self.get_session() as session:
            res = await session.execute(delete(SearchDocumentModel).where(SearchDocumentModel.doc_id == doc_id))
            await session.commit()
            return (res.rowcount or 0) > 0

    async def delete_by_module(self, module: str) -> int:
        async with self.get_session() as session:
            res = await session.execute(delete(SearchDocumentModel).where(SearchDocumentModel.module == module))
            await session.commit()
            return int(res.rowcount or 0)

    def _build_attribute_filters(
        self,
        filters: dict[str, Any],
        fields_schema: list[dict[str, Any]],
        dialect: str,
    ) -> list[Any]:
        """Construit les clauses WHERE paramétrées sur la colonne JSONB attributes."""
        clauses: list[Any] = []
        schema_by_key = {f["key"]: f for f in fields_schema if "key" in f}

        for raw_key, value in (filters or {}).items():
            if value is None or value == "":
                continue
            key = sanitize_field_key(str(raw_key))
            if not key:
                continue

            field_def = schema_by_key.get(key, {})
            ftype = field_def.get("type")

            if dialect == "postgresql":
                attr_text = SearchDocumentModel.attributes.op("->>")(key)
                if isinstance(value, dict) and ("min" in value or "max" in value or "from" in value or "to" in value):
                    if ftype == "date_range" or "from" in value or "to" in value:
                        if value.get("from"):
                            clauses.append(text(f"(attributes->>'{key}') >= :f_{key}_from").bindparams(**{f"f_{key}_from": str(value["from"])}))
                        if value.get("to"):
                            clauses.append(text(f"(attributes->>'{key}') <= :f_{key}_to").bindparams(**{f"f_{key}_to": str(value["to"])}))
                    else:
                        if value.get("min") is not None and value.get("min") != "":
                            clauses.append(
                                text(f"(attributes->>'{key}') ~ '^-?[0-9]+(\\.[0-9]+)?$' AND (attributes->>'{key}')::numeric >= :f_{key}_min")
                                .bindparams(**{f"f_{key}_min": float(value["min"])})
                            )
                        if value.get("max") is not None and value.get("max") != "":
                            clauses.append(
                                text(f"(attributes->>'{key}') ~ '^-?[0-9]+(\\.[0-9]+)?$' AND (attributes->>'{key}')::numeric <= :f_{key}_max")
                                .bindparams(**{f"f_{key}_max": float(value["max"])})
                            )
                elif isinstance(value, list):
                    clean_vals = [str(v) for v in value if v is not None and v != ""]
                    if clean_vals:
                        clauses.append(attr_text.in_(clean_vals))
                elif isinstance(value, bool) or ftype == "boolean":
                    bool_val = value if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes", "oui")
                    clauses.append(
                        text(f"lower(coalesce(attributes->>'{key}', '')) = :f_{key}_bool")
                        .bindparams(**{f"f_{key}_bool": "true" if bool_val else "false"})
                    )
                elif ftype == "text":
                    clauses.append(attr_text.ilike(f"%{value}%"))
                else:
                    clauses.append(attr_text == str(value))
            else:
                # Fallback générique SQLAlchemy (ex: SQLite en test unitaire)
                attr_col = cast(SearchDocumentModel.attributes[key], String)
                if isinstance(value, dict):
                    continue
                if isinstance(value, bool):
                    clauses.append(attr_col == ("true" if value else "false"))
                else:
                    clauses.append(attr_col.ilike(f"%{value}%"))

        return clauses

    async def search(
        self,
        query_text: str = "",
        scope: str | None = None,
        filters: dict[str, Any] | None = None,
        sort: str = "relevance",
        user_permissions: set[str] | None = None,
        is_superuser: bool = False,
        page: int = 1,
        limit: int = SearchConfig.DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        """Exécute une recherche combinant FTS pondéré, filtres JSONB et facettes."""
        q_clean = (query_text or "").strip()
        page = max(1, int(page))
        limit = max(1, min(int(limit), SearchConfig.MAX_LIMIT))
        offset = (page - 1) * limit

        sources = await self.get_sources(active_only=True)
        active_fields: list[dict[str, Any]] = []
        if scope and scope != "all" and ":" in scope:
            for s in sources:
                if s["source_key"] == scope:
                    active_fields = s.get("fields", [])
                    break
        else:
            for s in sources:
                active_fields.extend(s.get("fields", []))

        async with self.get_session() as session:
            bind = session.get_bind()
            dialect = getattr(getattr(bind, "dialect", None), "name", "")

            base_clauses: list[Any] = [SearchDocumentModel.is_active.is_(True)]

            # Contrôle d'accès léger via required_permission
            if not is_superuser:
                if user_permissions:
                    base_clauses.append(
                        or_(
                            SearchDocumentModel.required_permission.is_(None),
                            SearchDocumentModel.required_permission.in_(list(user_permissions)),
                        )
                    )
                else:
                    base_clauses.append(SearchDocumentModel.required_permission.is_(None))

            # Recherche texte
            rank_expr = None
            headline_expr = None
            if q_clean:
                if dialect == "postgresql":
                    ts_doc = (
                        func.setweight(func.to_tsvector(SearchConfig.FTS_LANGUAGE, func.coalesce(SearchDocumentModel.title, "")), literal_column("'A'::\"char\""))
                        .op("||")(func.setweight(func.to_tsvector(SearchConfig.FTS_LANGUAGE, func.coalesce(SearchDocumentModel.keywords, "")), literal_column("'B'::\"char\"")))
                        .op("||")(func.setweight(func.to_tsvector(SearchConfig.FTS_LANGUAGE, func.coalesce(SearchDocumentModel.subtitle, "")), literal_column("'C'::\"char\"")))
                        .op("||")(func.setweight(func.to_tsvector(SearchConfig.FTS_LANGUAGE, func.coalesce(SearchDocumentModel.content, "")), literal_column("'D'::\"char\"")))
                    )
                    ts_query = func.plainto_tsquery(SearchConfig.FTS_LANGUAGE, q_clean)
                    like_pat = f"%{q_clean}%"
                    base_clauses.append(
                        or_(
                            ts_doc.op("@@")(ts_query),
                            SearchDocumentModel.title.ilike(like_pat),
                            SearchDocumentModel.keywords.ilike(like_pat),
                        )
                    )
                    rank_expr = func.ts_rank(ts_doc, ts_query)
                    headline_expr = func.ts_headline(
                        SearchConfig.FTS_LANGUAGE,
                        func.coalesce(SearchDocumentModel.content, SearchDocumentModel.subtitle, SearchDocumentModel.title),
                        ts_query,
                        literal_column("'MaxWords=28, MinWords=10, ShortWord=3, StartSel=<mark>, StopSel=</mark>'"),
                    )
                else:
                    like_pat = f"%{q_clean}%"
                    base_clauses.append(
                        or_(
                            SearchDocumentModel.title.ilike(like_pat),
                            SearchDocumentModel.keywords.ilike(like_pat),
                            SearchDocumentModel.subtitle.ilike(like_pat),
                            SearchDocumentModel.content.ilike(like_pat),
                        )
                    )

            # Compteurs par source (avant filtre de scope, pour les onglets)
            scope_stmt = (
                select(
                    SearchDocumentModel.module,
                    SearchDocumentModel.entity_type,
                    func.count(SearchDocumentModel.doc_id),
                )
                .where(and_(*base_clauses))
                .group_by(SearchDocumentModel.module, SearchDocumentModel.entity_type)
            )
            scope_rows = (await session.execute(scope_stmt)).all()
            scope_counts = {f"{m}:{et}": int(cnt) for m, et, cnt in scope_rows}

            # Application du scope (onglet) et des filtres personnalisés
            filtered_clauses = list(base_clauses)
            if scope and scope != "all" and ":" in scope:
                mod, etype = scope.split(":", 1)
                filtered_clauses.append(SearchDocumentModel.module == mod)
                filtered_clauses.append(SearchDocumentModel.entity_type == etype)

            filtered_clauses.extend(self._build_attribute_filters(filters or {}, active_fields, dialect))

            # Total paginé
            total_stmt = select(func.count(SearchDocumentModel.doc_id)).where(and_(*filtered_clauses))
            total = int((await session.execute(total_stmt)).scalar() or 0)

            # Tri
            order_clauses = []
            if sort and sort.startswith("attr:") and dialect == "postgresql":
                parts = sort.split(":")
                s_key = sanitize_field_key(parts[1]) if len(parts) > 1 else None
                s_dir = parts[2].lower() if len(parts) > 2 else "asc"
                if s_key:
                    col_expr = text(
                        f"CASE WHEN (attributes->>'{s_key}') ~ '^-?[0-9]+(\\.[0-9]+)?$' "
                        f"THEN (attributes->>'{s_key}')::numeric ELSE NULL END "
                        f"{'DESC NULLS LAST' if s_dir == 'desc' else 'ASC NULLS LAST'}"
                    )
                    order_clauses.append(col_expr)
            elif sort == "relevance" and rank_expr is not None:
                order_clauses.append(rank_expr.desc())
            order_clauses.append(SearchDocumentModel.updated_at.desc())

            cols = [SearchDocumentModel]
            if rank_expr is not None:
                cols.append(rank_expr.label("score"))
            if headline_expr is not None:
                cols.append(headline_expr.label("snippet"))

            query_stmt = (
                select(*cols)
                .where(and_(*filtered_clauses))
                .order_by(*order_clauses)
                .offset(offset)
                .limit(limit)
            )
            rows = (await session.execute(query_stmt)).all()

            results = []
            for row in rows:
                doc: SearchDocumentModel = row[0]
                score = float(row.score) if hasattr(row, "score") and row.score is not None else 0.0
                snippet = row.snippet if hasattr(row, "snippet") and row.snippet else (doc.content or doc.subtitle or "")[:220]
                results.append(
                    {
                        "doc_id": doc.doc_id,
                        "module": doc.module,
                        "entity_type": doc.entity_type,
                        "entity_id": doc.entity_id,
                        "title": doc.title,
                        "subtitle": doc.subtitle,
                        "snippet": snippet,
                        "url": doc.url,
                        "attributes": doc.attributes or {},
                        "metadata": doc.metadata_json or {},
                        "score": round(score, 4),
                        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
                    }
                )

            # Calcul des facettes dynamiques pour les champs marqués facet=True (PostgreSQL)
            field_facets: dict[str, list[dict[str, Any]]] = {}
            if dialect == "postgresql" and scope and scope != "all":
                for f in active_fields:
                    if not f.get("facet"):
                        continue
                    fkey = f["key"]
                    facet_stmt = (
                        select(
                            SearchDocumentModel.attributes.op("->>")(fkey).label("val"),
                            func.count(SearchDocumentModel.doc_id).label("cnt"),
                        )
                        .where(and_(*base_clauses, SearchDocumentModel.module == scope.split(":", 1)[0], SearchDocumentModel.entity_type == scope.split(":", 1)[1]))
                        .group_by(text("val"))
                        .order_by(text("cnt DESC"))
                        .limit(25)
                    )
                    f_rows = (await session.execute(facet_stmt)).all()
                    field_facets[fkey] = [
                        {"value": r.val, "count": int(r.cnt)}
                        for r in f_rows
                        if r.val is not None and r.val != ""
                    ]

            return {
                "results": results,
                "total": total,
                "page": page,
                "limit": limit,
                "scope_counts": scope_counts,
                "field_facets": field_facets,
            }

    async def suggest(self, query_text: str, limit: int = SearchConfig.DEFAULT_SUGGEST_LIMIT) -> list[dict[str, Any]]:
        """Retourne des suggestions rapides sur le titre et les mots-clés."""
        q_clean = (query_text or "").strip()
        if len(q_clean) < 2:
            return []
        like_pat = f"%{q_clean}%"
        async with self.get_session() as session:
            stmt = (
                select(
                    SearchDocumentModel.doc_id,
                    SearchDocumentModel.title,
                    SearchDocumentModel.module,
                    SearchDocumentModel.entity_type,
                    SearchDocumentModel.url,
                )
                .where(
                    and_(
                        SearchDocumentModel.is_active.is_(True),
                        or_(
                            SearchDocumentModel.title.ilike(like_pat),
                            SearchDocumentModel.keywords.ilike(like_pat),
                        ),
                    )
                )
                .order_by(SearchDocumentModel.updated_at.desc())
                .limit(max(1, min(int(limit), 20)))
            )
            rows = (await session.execute(stmt)).all()
            return [
                {
                    "doc_id": r.doc_id,
                    "title": r.title,
                    "module": r.module,
                    "entity_type": r.entity_type,
                    "url": r.url,
                }
                for r in rows
            ]
