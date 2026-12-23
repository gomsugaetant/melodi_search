import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from core.tasks.registry import TaskRegistry
from modules.melodi_search.services.search_service import SearchService
from modules.melodi_search.tasks.search_tasks import register_search_tasks


class TestSearchTaskManager(unittest.IsolatedAsyncioTestCase):
    async def test_enqueue_reindex_dispatches_task(self):
        app = SimpleNamespace()
        app.task_manager = MagicMock()
        app.task_manager.dispatch = AsyncMock(return_value="task_search_42")
        module = SimpleNamespace(app=app)

        svc = SearchService(module)
        res = await svc.enqueue_reindex(batch_size=250)

        self.assertTrue(res["success"])
        self.assertTrue(res["queued"])
        self.assertEqual(res["task_id"], "task_search_42")
        app.task_manager.dispatch.assert_awaited_once_with("melodi_search.reindex_all", batch_size=250)

    async def test_register_and_run_search_reindex_task(self):
        fake_svc = MagicMock()
        fake_svc.reindex_all = AsyncMock(return_value={"success": True, "indexed": 17})
        module = SimpleNamespace(search_service=fake_svc)

        register_search_tasks(module)
        task_def = TaskRegistry.get_instance().get("melodi_search.reindex_all")
        self.assertIsNotNone(task_def)

        res = await task_def.func(batch_size=100)
        self.assertEqual(res, {"success": True, "indexed": 17})
        fake_svc.reindex_all.assert_awaited_once_with(batch_size=100)


if __name__ == "__main__":
    unittest.main()
