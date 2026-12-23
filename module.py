from __future__ import annotations

from typing import Any
from core.module import ApplicationModule, Permission
from modules.melodi_search.controllers.api import SearchAPIController
from modules.melodi_search.controllers.web import SearchWebController
from modules.melodi_search.services import SearchService


class MelodiSearchModule(ApplicationModule):
    """Module de moteur de recherche unifié style Google avec champs personnalisés et filtrage dynamique."""

    def __init__(self):
        super().__init__(name="melodi_search", router_name="melodi_search")
        self.search_service: SearchService | None = None

    def _get_permissions(self):
        return [
            Permission(self, "search:read", description="Effectuer des recherches dans l'ERP"),
            Permission(self, "search:admin", description="Déclencher la réindexation globale"),
        ]

    async def run_dev_migrations(self):
        from modules.melodi_search.models import SearchDocumentModel, SearchSourceModel
        await self.app.db.create_all([SearchDocumentModel, SearchSourceModel])
        if self.search_service:
            await self.search_service.repo.ensure_indexes()

    async def load(self):
        self.permissions = self._get_permissions()
        self.search_service = SearchService(self)
        from modules.melodi_search.tasks import register_search_tasks
        register_search_tasks(self)

        if getattr(getattr(self.app, "server", None), "app", None) and self.app.server.app.debug:
            await self.run_dev_migrations()

        # Routes API
        for router in (self.api_router, self.api_admin_router):
            router.add_route("/sources", SearchAPIController.get_sources, methods=["GET"])
            router.add_route("/search", SearchAPIController.search, methods=["GET", "POST"])
            router.add_route("/suggest", SearchAPIController.suggest, methods=["GET"])
            router.add_route("/reindex", SearchAPIController.reindex, methods=["POST"])
            router.add_route("/reindex/status", SearchAPIController.reindex_status, methods=["GET"])

        # Route Web SPA
        self.admin_router.add_route("/", SearchWebController.index, methods=["GET"])

        # Hooks exposés aux autres modules (découplage strict)
        self.add_action("register_source", self.action_register_source)
        self.add_action("index_document", self.action_index_document)
        self.add_action("remove_document", self.action_remove_document)

        self.add_navigation()
        await self.integration_with_module("base", self._register_spotlight_extensions)

    async def _register_spotlight_extensions(self, base_module):
        """Enregistre la commande de navigation de melodi_search dans le Spotlight."""
        await base_module.execute_action("register_spotlight_command", {
            "id": "melodi_search:open_search",
            "module": "melodi_search",
            "title": "Recherche globale",
            "subtitle": "Rechercher dans tous les documents indexés de l'ERP",
            "icon": "search",
            "mode": "/",
            "category": "Recherche",
            "keywords": ["recherche", "search", "documents", "index", "trouver"],
            "action_type": "navigate",
            "url": "/admin/melodi_search/",
            "required_permission": "melodi_search.search:read",
            "priority": 84,
        })

    async def action_register_source(self, payload: dict[str, Any]):
        if not self.search_service:
            return {"success": False, "error": "SearchService non initialisé"}
        return await self.search_service.register_source(payload)

    async def action_index_document(self, payload: dict[str, Any]):
        if not self.search_service:
            return {"success": False, "error": "SearchService non initialisé"}
        return await self.search_service.index_document(payload)

    async def action_remove_document(self, payload: dict[str, Any]):
        if not self.search_service:
            return {"success": False, "error": "SearchService non initialisé"}
        return await self.search_service.remove_document(payload)

    def add_navigation(self):
        self.register_navigation(
            label="Recherche",
            icon="name=search&fill=white",
            url="/admin/melodi_search/",
            priority=15,
            required_permission="melodi_search.search:read",
        )


module = MelodiSearchModule()
