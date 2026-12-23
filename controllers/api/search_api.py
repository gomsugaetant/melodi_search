from __future__ import annotations

import json
from typing import Any
from core.routing import Request, Response
from core.routing.decorator import require_permission
from modules.melodi_search.config import SearchConfig
from modules.melodi_search.services.search_service import SearchService


class SearchAPIController:
    """Contrôleur API REST pour la recherche globale et le filtrage dynamique."""

    @staticmethod
    def _get_service(request: Request) -> SearchService:
        module = getattr(request, "module", None) or request.app.module_manager.modules.get("melodi_search")
        if module and getattr(module, "search_service", None):
            return module.search_service
        return SearchService(module)

    @staticmethod
    def _extract_user_context(request: Request) -> tuple[Any, set[str], bool]:
        user = getattr(request, "user", None)
        if not user:
            return None, set(), False
        is_super = bool(getattr(user, "is_superuser", False))
        perms = set(getattr(user, "permissions", None) or [])
        return user, perms, is_super

    @staticmethod
    def _parse_query_filters(query: dict[str, Any]) -> dict[str, Any]:
        """Parse ?filters={...} ou ?f.category=Audio&f.price_min=100&f.price_max=500."""
        filters: dict[str, Any] = {}
        raw_json = query.get("filters")
        if isinstance(raw_json, str) and raw_json.strip():
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict):
                    filters.update(parsed)
            except Exception:
                pass
        elif isinstance(raw_json, dict):
            filters.update(raw_json)

        for k, v in (query or {}).items():
            if not isinstance(k, str) or not k.startswith("f.") or v == "" or v is None:
                continue
            field_expr = k[2:]
            if field_expr.endswith("_min"):
                fname = field_expr[:-4]
                filters.setdefault(fname, {})
                if isinstance(filters[fname], dict):
                    filters[fname]["min"] = v
            elif field_expr.endswith("_max"):
                fname = field_expr[:-4]
                filters.setdefault(fname, {})
                if isinstance(filters[fname], dict):
                    filters[fname]["max"] = v
            elif field_expr.endswith("_from"):
                fname = field_expr[:-5]
                filters.setdefault(fname, {})
                if isinstance(filters[fname], dict):
                    filters[fname]["from"] = v
            elif field_expr.endswith("_to"):
                fname = field_expr[:-3]
                filters.setdefault(fname, {})
                if isinstance(filters[fname], dict):
                    filters[fname]["to"] = v
            else:
                filters[field_expr] = v
        return filters

    @staticmethod
    @require_permission("melodi_search.search:read")
    async def get_sources(request: Request, response: Response):
        try:
            svc = SearchAPIController._get_service(request)
            sources = await svc.get_sources()
            return response.send_json({"success": True, "data": sources})
        except Exception as e:
            return response.send_json({"success": False, "error": str(e)}, status=500)

    @staticmethod
    @require_permission("melodi_search.search:read")
    async def search(request: Request, response: Response):
        try:
            svc = SearchAPIController._get_service(request)
            body = getattr(request, "json", None) or {}
            query = getattr(request, "query", None) or {}

            q = body.get("q") if "q" in body else query.get("q", "")
            scope = body.get("scope") if "scope" in body else query.get("scope", "all")
            sort = body.get("sort") if "sort" in body else query.get("sort", "relevance")
            page = body.get("page") if "page" in body else query.get("page", 1)
            limit = body.get("limit") if "limit" in body else query.get("limit", SearchConfig.DEFAULT_LIMIT)

            filters = body.get("filters") if isinstance(body.get("filters"), dict) else SearchAPIController._parse_query_filters(query)
            user, perms, is_super = SearchAPIController._extract_user_context(request)

            data = await svc.search(
                query_text=str(q or ""),
                scope=str(scope or "all"),
                filters=filters,
                sort=str(sort or "relevance"),
                user_permissions=perms,
                is_superuser=is_super,
                page=int(page or 1),
                limit=int(limit or SearchConfig.DEFAULT_LIMIT),
                user=user,
            )
            return response.send_json({"success": True, "data": data})
        except Exception as e:
            return response.send_json({"success": False, "error": str(e)}, status=500)

    @staticmethod
    @require_permission("melodi_search.search:read")
    async def suggest(request: Request, response: Response):
        try:
            svc = SearchAPIController._get_service(request)
            query = getattr(request, "query", None) or {}
            q = str(query.get("q", ""))
            limit = int(query.get("limit", SearchConfig.DEFAULT_SUGGEST_LIMIT))
            items = await svc.suggest(query_text=q, limit=limit)
            return response.send_json({"success": True, "data": items})
        except Exception as e:
            return response.send_json({"success": False, "error": str(e)}, status=500)

    @staticmethod
    @require_permission("melodi_search.search:admin")
    async def reindex(request: Request, response: Response):
        try:
            svc = SearchAPIController._get_service(request)
            body = getattr(request, "json", None) or {}
            sync_mode = bool(body.get("sync", False))
            batch_size = int(body.get("batch_size", 500) or 500)

            if sync_mode:
                res = await svc.reindex_all(batch_size=batch_size)
                return response.send_json({
                    "success": True,
                    "queued": False,
                    "data": res,
                    "message": f"{res.get('indexed', 0)} document(s) réindexé(s)",
                })

            res = await svc.enqueue_reindex(batch_size=batch_size)
            if res.get("queued"):
                return response.send_json({
                    "success": True,
                    "queued": True,
                    "task_id": res.get("task_id"),
                    "data": res,
                    "message": "Réindexation lancée en arrière-plan.",
                })
            return response.send_json({
                "success": True,
                "queued": False,
                "data": res,
                "message": f"{res.get('indexed', 0)} document(s) réindexé(s)",
            })
        except Exception as e:
            return response.send_json({"success": False, "error": str(e)}, status=500)

    @staticmethod
    @require_permission("melodi_search.search:admin")
    async def reindex_status(request: Request, response: Response):
        try:
            query = getattr(request, "query", None) or {}
            task_id = str(query.get("task_id") or "").strip()
            if not task_id:
                return response.send_json({"success": False, "error": "Paramètre 'task_id' requis."}, status=400)
            tm = getattr(request.app, "task_manager", None)
            if tm is None:
                return response.send_json({"success": False, "error": "TaskManager indisponible."}, status=503)
            status = await tm.get_status(task_id)
            result = await tm.get_result(task_id) if str(status).upper() in ("SUCCESS", "FAILURE", "COMPLETED", "FAILED") else None
            return response.send_json({
                "success": True,
                "task_id": task_id,
                "status": str(status),
                "result": result,
            })
        except Exception as e:
            return response.send_json({"success": False, "error": str(e)}, status=500)
