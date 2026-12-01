"""ER tuning: auto-keyword default switch."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import app.translation_service as ts


class _Redis:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value


class AutoKeywordsDefaultTest(unittest.IsolatedAsyncioTestCase):
    async def test_deployment_default_off_applies_to_unset_sessions(self):
        rooms = MagicMock()
        rooms.find_one = AsyncMock(return_value={"sid": "r"})
        with patch.object(ts, "rooms_collection", rooms), patch.object(ts, "_AUTO_KEYWORDS_DEFAULT", False):
            self.assertFalse(await ts.get_session_auto_keywords(_Redis(), "r"))

    async def test_explicit_session_choice_wins_over_default(self):
        rooms = MagicMock()
        rooms.find_one = AsyncMock(return_value={"sid": "r", "auto_keywords": True})
        with patch.object(ts, "rooms_collection", rooms), patch.object(ts, "_AUTO_KEYWORDS_DEFAULT", False):
            self.assertTrue(await ts.get_session_auto_keywords(_Redis(), "r"))


if __name__ == "__main__":
    unittest.main()
