from __future__ import annotations

from core.routing import Request, Response
from core.routing.decorator import require_permission
from core.page_builder import Page, Component
from base.components import admin_layout


class SearchWebController:
    """Contrôleur Web SPA pour MELODI Search (/admin/melodi_search)."""

    @staticmethod
    @require_permission("melodi_search.search:read")
    async def index(request: Request, response: Response):
        content = Component(module_name="melodi_search", name="search_shell")
        content.add_template("spa/search_shell.html")
        page = Page("Recherche Globale", admin_layout(content))
        return await response.render_page(page)
