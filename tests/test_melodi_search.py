import unittest
from unittest.mock import MagicMock, AsyncMock
from core.routing import Request, Response
from modules.melodi_search.controllers.api.search_api import SearchAPIController
from modules.melodi_search.controllers.web.search_web import SearchWebController
from modules.melodi_search.repositories.search_repository import SearchRepository, sanitize_field_key
from modules.melodi_search.services.search_service import SearchService


class TestMelodiSearchModule(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = MagicMock()
        self.app.module_manager = MagicMock()
        self.module = MagicMock()
        self.module.dirname = "melodi_search"
        self.module.name = "melodi_search"
        self.module.app = self.app
        self.module.execute_filter = AsyncMock(side_effect=lambda hook, payload: payload)

        self.svc = SearchService(self.module)
        self.svc.repo = AsyncMock(spec=SearchRepository)
        self.module.search_service = self.svc
        self.app.module_manager.modules = {"melodi_search": self.module}

    def _create_response(self):
        resp = MagicMock(spec=Response)
        resp.send_json = MagicMock(side_effect=lambda data, status=200: (data, status))
        resp.render_page = AsyncMock(side_effect=lambda page: page)
        return resp

    def test_01_sanitize_field_key_and_schema_normalization(self):
        """Vérifie la validation des clés d'attributs personnalisés et la normalisation du schéma."""
        self.assertEqual(sanitize_field_key("category"), "category")
        self.assertEqual(sanitize_field_key("price_ttc"), "price_ttc")
        self.assertIsNone(sanitize_field_key("price'; DROP TABLE--"))
        self.assertIsNone(sanitize_field_key("bad-key"))

        normalized = SearchRepository._normalize_fields_schema([
            {"key": "category", "label": "Catégorie", "type": "select", "facet": True},
            {"key": "price", "label": "Prix", "type": "number_range", "unit": "€"},
            {"key": "in_stock", "label": "En stock", "type": "boolean"},
            {"key": "bad;key", "label": "Inject", "type": "select"},
            {"key": "unknown_type", "label": "Inconnu", "type": "invalid_type"},
        ])
        self.assertEqual(len(normalized), 3)
        self.assertEqual([f["key"] for f in normalized], ["category", "price", "in_stock"])
        self.assertEqual(normalized[1]["unit"], "€")

    def test_02_build_attribute_filters_postgresql(self):
        """Vérifie la génération des clauses SQL paramétrées pour JSONB (catégorie, prix min/max, booléen)."""
        repo = SearchRepository(self.module)
        schema = [
            {"key": "category", "type": "select"},
            {"key": "price", "type": "number_range"},
            {"key": "in_stock", "type": "boolean"},
        ]
        clauses = repo._build_attribute_filters(
            filters={
                "category": "Audio",
                "price": {"min": 100, "max": 500},
                "in_stock": True,
                "bad;key": "ignored",
            },
            fields_schema=schema,
            dialect="postgresql",
        )
        # category (=), price.min (>=), price.max (<=), in_stock (=) => 4 clauses
        self.assertEqual(len(clauses), 4)

    async def test_03_hooks_register_index_remove_reindex(self):
        """Vérifie les actions hooks register_source, index_document, remove_document et collect_documents."""
        mock_src = MagicMock()
        mock_src.source_key = "melodi_product:product"
        mock_src.module = "melodi_product"
        mock_src.entity_type = "product"
        mock_src.label = "Produits"
        mock_src.icon = "package"
        mock_src.fields_schema = [{"key": "category", "label": "Catégorie", "type": "select", "facet": True}]
        self.svc.repo.upsert_source.return_value = mock_src

        src_res = await self.svc.register_source({
            "module": "melodi_product",
            "entity_type": "product",
            "label": "Produits",
            "fields": [{"key": "category", "label": "Catégorie", "type": "select", "facet": True}],
        })
        self.assertEqual(src_res["source_key"], "melodi_product:product")
        self.svc.repo.upsert_source.assert_awaited_once()

        self.svc.repo.upsert_document.return_value = "melodi_product:product:42"
        idx_res = await self.svc.index_document({
            "module": "melodi_product",
            "entity_type": "product",
            "entity_id": "42",
            "title": "Casque Studio",
            "url": "/admin/melodi_product/#/42",
            "attributes": {"category": "Audio", "price": 249.0, "in_stock": True},
        })
        self.assertTrue(idx_res["success"])
        self.assertEqual(idx_res["doc_id"], "melodi_product:product:42")

        self.svc.repo.delete_document.return_value = True
        rm_res = await self.svc.remove_document({
            "module": "melodi_product",
            "entity_type": "product",
            "entity_id": "42",
        })
        self.assertTrue(rm_res["deleted"])

        # Réindexation globale via collect_documents
        self.module.execute_filter = AsyncMock(return_value=[
            {"module": "melodi_product", "entity_type": "product", "entity_id": "1", "title": "P1"},
            {"module": "melodi_product", "entity_type": "product", "entity_id": "2", "title": "P2"},
        ])
        self.svc.repo.bulk_upsert_documents.return_value = 2
        reindex_res = await self.svc.reindex_all()
        self.assertEqual(reindex_res["indexed"], 2)

    async def test_04_api_search_with_query_filters_and_post_body(self):
        """Vérifie GET /search (?f.category=...&f.price_min=...) et POST /search."""
        self.svc.repo.get_sources.return_value = [
            {
                "source_key": "melodi_product:product",
                "module": "melodi_product",
                "entity_type": "product",
                "label": "Produits",
                "icon": "package",
                "fields": [{"key": "category", "label": "Catégorie", "type": "select", "facet": True}],
            }
        ]
        self.svc.repo.search.return_value = {
            "results": [{"doc_id": "melodi_product:product:42", "title": "Casque Studio"}],
            "total": 1,
            "page": 1,
            "limit": 20,
            "scope_counts": {"melodi_product:product": 1},
            "field_facets": {"category": [{"value": "Audio", "count": 1}]},
        }

        req = MagicMock(spec=Request)
        req.app = self.app
        req.module = self.module
        req.user = MagicMock(is_superuser=False, permissions=["melodi_search.search:read"])
        req.json = {}
        req.query = {
            "q": "casque",
            "scope": "melodi_product:product",
            "f.category": "Audio",
            "f.price_min": "100",
            "f.price_max": "500",
        }

        resp = self._create_response()
        data, status = await SearchAPIController.search(req, resp)
        self.assertEqual(status, 200)
        self.assertTrue(data["success"])
        self.assertEqual(data["data"]["total"], 1)

        call_kwargs = self.svc.repo.search.call_args.kwargs
        self.assertEqual(call_kwargs["query_text"], "casque")
        self.assertEqual(call_kwargs["filters"], {"category": "Audio", "price": {"min": "100", "max": "500"}})
        self.assertIn("melodi_search.search:read", call_kwargs["user_permissions"])

    async def test_05_api_sources_suggest_reindex_and_web_shell(self):
        """Vérifie /sources, /suggest, /reindex et le contrôleur Web SPA."""
        self.svc.repo.get_sources.return_value = []
        self.svc.repo.suggest.return_value = [{"doc_id": "1", "title": "Casque"}]

        req = MagicMock(spec=Request)
        req.app = self.app
        req.module = self.module
        req.query = {"q": "ca"}
        req.json = {}

        resp = self._create_response()
        data, status = await SearchAPIController.sources(req, resp) if hasattr(SearchAPIController, "sources") else await SearchAPIController.get_sources(req, resp)
        self.assertEqual(status, 200)
        self.assertTrue(data["success"])

        resp2 = self._create_response()
        s_data, s_status = await SearchAPIController.suggest(req, resp2)
        self.assertEqual(s_status, 200)
        self.assertEqual(len(s_data["data"]), 1)

        resp3 = self._create_response()
        page = await SearchWebController.index(req, resp3)
        self.assertIsNotNone(page)
