from __future__ import annotations

from typing import Any
from modules.melodi_search.config import SearchConfig
from modules.melodi_search.repositories.search_repository import SearchRepository


class SearchService:
    """Service métier pour l'indexation par hooks et la recherche dynamique."""

    def __init__(self, module):
        self.module = module
        self.repo = SearchRepository(module)

    async def register_source(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Enregistre ou met à jour une source indexable et ses champs personnalisés."""
        if not payload or not payload.get("module") or not payload.get("entity_type"):
            raise ValueError("Les champs 'module' et 'entity_type' sont requis pour register_source.")
        src = await self.repo.upsert_source(payload)
        return {
            "source_key": src.source_key,
            "module": src.module,
            "entity_type": src.entity_type,
            "label": src.label,
            "icon": src.icon,
            "fields": src.fields_schema or [],
        }

    async def index_document(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Indexe ou met à jour un document envoyé par un module via hook."""
        for required in ("module", "entity_type", "entity_id", "title"):
            if not payload.get(required):
                raise ValueError(f"Champ '{required}' requis pour index_document.")
        doc_id = await self.repo.upsert_document(payload)
        return {"success": True, "doc_id": doc_id}

    async def remove_document(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Supprime un document (ou tous les documents d'un module) de l'index."""
        module = payload.get("module")
        if not module:
            raise ValueError("Champ 'module' requis pour remove_document.")
        entity_type = payload.get("entity_type")
        entity_id = payload.get("entity_id")
        if entity_type and entity_id:
            deleted = await self.repo.delete_document(str(module), str(entity_type), str(entity_id))
            return {"success": True, "deleted": deleted}
        count = await self.repo.delete_by_module(str(module))
        return {"success": True, "deleted_count": count}

    async def get_sources(self) -> list[dict[str, Any]]:
        """Retourne les sources enregistrées et leurs schémas de champs."""
        return await self.repo.get_sources(active_only=True)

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
        user: Any = None,
    ) -> dict[str, Any]:
        """Exécute la recherche, applique le filtre hook optionnel et renvoie les facettes."""
        data = await self.repo.search(
            query_text=query_text,
            scope=scope,
            filters=filters,
            sort=sort,
            user_permissions=user_permissions,
            is_superuser=is_superuser,
            page=page,
            limit=limit,
        )

        # Filter hook optionnel permettant aux modules sources d'affiner les résultats
        if self.module and hasattr(self.module, "execute_filter"):
            hook_payload = {
                "results": data["results"],
                "query": query_text,
                "scope": scope,
                "user": user,
            }
            filtered = await self.module.execute_filter("filter_results", hook_payload)
            if isinstance(filtered, dict) and isinstance(filtered.get("results"), list):
                data["results"] = filtered["results"]

        data["sources"] = await self.get_sources()
        return data

    async def suggest(self, query_text: str, limit: int = SearchConfig.DEFAULT_SUGGEST_LIMIT) -> list[dict[str, Any]]:
        return await self.repo.suggest(query_text=query_text, limit=limit)

    async def reindex_all(self, batch_size: int = 500) -> dict[str, Any]:
        """Collecte les documents de tous les modules abonnés via le filter hook collect_documents."""
        collected: list[dict[str, Any]] = []
        if self.module and hasattr(self.module, "execute_filter"):
            res = await self.module.execute_filter("collect_documents", [])
            if isinstance(res, list):
                collected = [d for d in res if isinstance(d, dict) and d.get("module") and d.get("entity_type") and d.get("entity_id")]

        indexed = 0
        for i in range(0, len(collected), batch_size):
            batch = collected[i : i + batch_size]
            indexed += await self.repo.bulk_upsert_documents(batch)

        return {"success": True, "indexed": indexed}

    async def enqueue_reindex(self, batch_size: int = 500) -> dict[str, Any]:
        """Planifie une réindexation complète via app.task_manager (fallback synchrone si absent)."""
        app = getattr(self.module, "app", None)
        task_manager = getattr(app, "task_manager", None) if app is not None else None
        if task_manager is not None and hasattr(task_manager, "dispatch"):
            task_id = await task_manager.dispatch("melodi_search.reindex_all", batch_size=int(batch_size or 500))
            return {"success": True, "queued": True, "task_id": task_id}

        res = await self.reindex_all(batch_size=batch_size)
        return {**res, "queued": False, "task_id": None}
