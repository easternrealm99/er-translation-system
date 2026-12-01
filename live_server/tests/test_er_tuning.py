"""ER tuning: auto-keyword default switch and generated models.toml."""
import importlib.util
import tomllib
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import app.translation_service as ts

ROOT = Path(__file__).resolve().parent.parent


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


class ErModelsBuildTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("build_er_models", ROOT / "scripts" / "build_er_models.py")
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def test_merge_keeps_upstream_and_applies_override(self):
        merged, text = self.mod.build()
        self.assertEqual(tomllib.loads(text), merged)
        with (ROOT / "app" / "secret" / "models.example.toml").open("rb") as f:
            example = tomllib.load(f)
        # Upstream prompts and partial-lane models stay untouched.
        self.assertEqual(merged["prompts"], example["prompts"])
        self.assertEqual(merged["providers"]["gemini"]["translate"], example["providers"]["gemini"]["translate"])
        self.assertEqual(merged["providers"]["gemini"]["commit"]["model"], "gemini-3.5-flash")
        self.assertIn("furigana", merged["language_guidance"]["ja-JP"])
        self.assertIn("zh-Hant-TW", merged["language_guidance"])

    def test_dump_round_trips_tricky_strings(self):
        data = {"a": {"s": 'quote " and \\ and """ triple\nline2', "n": 1.5, "b": False, "l": ["x", "y"]},
                "k": {"zh-Hans-CN": "简体"}}
        self.assertEqual(tomllib.loads(self.mod.dump(data)), data)


if __name__ == "__main__":
    unittest.main()
