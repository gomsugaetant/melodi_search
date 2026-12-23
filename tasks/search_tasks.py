from __future__ import annotations

import logging
from typing import Any

from core.tasks.registry import task

logger = logging.getLogger("melodi_search.tasks")


def register_search_tasks(module: Any) -> None:
    """Enregistre les tâches asynchrones de melodi_search dans le TaskRegistry."""

    @task("melodi_search.reindex_all", module="melodi_search")
    async def reindex_all_task(batch_size: int = 500) -> dict[str, Any]:
        svc = getattr(module, "search_service", None)
        if svc is None:
            logger.error("[melodi_search.tasks] SearchService non initialisé.")
            return {"success": False, "error": "SearchService non initialisé", "indexed": 0}
        return await svc.reindex_all(batch_size=int(batch_size or 500))
