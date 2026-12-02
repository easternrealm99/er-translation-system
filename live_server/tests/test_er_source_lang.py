"""ER: a line already in the target language is not sent to the translation model."""
import unittest
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import app.translation_service as ts
from app.er_source_lang import confident_source_language, is_same_language, language_family

ZH, JA, EN = "zh-Hans-CN", "ja-JP", "en-US"


class ConfidentSourceLanguageTest(unittest.TestCase):
    def test_clear_cases(self):
        cases = {
            "今天的展览从这里开始。": "zh",
            "谢谢。": "zh",
            "我们用AI做现场翻译。": "zh",
            "他的意思是說倒是可以來。": "zh",  # Traditional Chinese
            "この作品はいつ頃のものですか？": "ja",
            "AIで翻訳します。": "ja",
            "Thank you very much.": "en",
        }
        for text, lang in cases.items():
            with self.subTest(text=text):
                self.assertEqual(confident_source_language(text), lang)

    def test_unsure_cases_are_translated_as_before(self):
        for text in (
            "東京国立博物館。",  # kanji only, shared by Chinese and Japanese
            "陰陽五行。",
            "北京第一中",
            "他说ありがとう",  # mixed Chinese and Japanese
            "Café au lait",  # not plain English
            "안녕하세요",
            "……",
            "",
        ):
            with self.subTest(text=text):
                self.assertIsNone(confident_source_language(text))

    def test_language_family(self):
        self.assertEqual(language_family("zh-Hant-TW"), "zh")
        self.assertEqual(language_family("cmn-Hans-CN"), "zh")
        self.assertEqual(language_family("ja"), "ja")
        self.assertEqual(language_family("en-GB"), "en")
        self.assertIsNone(language_family("yue-Hant-HK"))
        self.assertIsNone(language_family("de"))
        self.assertFalse(is_same_language("Guten Tag", "de"))


class SkipSameLanguageTranslationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.translator = MagicMock()
        self.translator.correct = AsyncMock(side_effect=lambda **kw: kw["text"])
        self.translator.translate = AsyncMock(side_effect=lambda **kw: f"{kw['language']}:{kw['text']}")
        self.rules: list[dict] = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        patches = {
            "get_session_ai_provider": AsyncMock(return_value=""),
            "get_translator": MagicMock(return_value=self.translator),
            "get_session_languages": AsyncMock(return_value=[ZH, JA, EN]),
            "get_text_dictionary": AsyncMock(side_effect=lambda *_: self.rules),
            "get_keywords_and_locked": AsyncMock(return_value=({}, [])),
            "get_session_translate_tone": AsyncMock(return_value=""),
            "get_session_scribe_language": AsyncMock(return_value=""),
            "get_glossary": AsyncMock(return_value=[]),
            "rerank_keywords": AsyncMock(),
        }
        for name, mock in patches.items():
            stack.enter_context(patch.object(ts, name, mock))

    async def _run(self, text: str, partial: bool = False) -> dict:
        data = {"text": text, "partial": partial, "start_time": 1.0, "end_time": 2.0}
        out = await ts.translate_transcription("room", data, {"transcriptions": []}, None, skip_correction=False)
        return out["result"]["translated"]

    def _translated_into(self) -> list[str]:
        return sorted(c.kwargs["language"] for c in self.translator.translate.call_args_list)

    async def test_chinese_line_keeps_its_source_for_chinese(self):
        out = await self._run("我们今天讨论阴阳五行。")
        self.assertEqual(out[ZH], "我们今天讨论阴阳五行。")
        self.assertEqual(self._translated_into(), [EN, JA])

    async def test_japanese_and_english_lines(self):
        out = await self._run("この作品はいつ頃のものですか？")
        self.assertEqual(out[JA], "この作品はいつ頃のものですか？")
        self.assertEqual(self._translated_into(), [EN, ZH])
        self.translator.translate.reset_mock()
        out = await self._run("Thank you very much.", partial=True)
        self.assertEqual(out[EN], "Thank you very much.")
        self.assertEqual(self._translated_into(), [JA, ZH])

    async def test_unsure_line_is_translated_into_every_language(self):
        await self._run("東京国立博物館。")
        self.assertEqual(self._translated_into(), [EN, JA, ZH])

    async def test_kept_source_still_gets_script_and_display_dictionary(self):
        # Traditional source into a Simplified target is converted; display rules still apply.
        self.rules = [{"from": "阴阳", "to": "陰陽", "target": ZH}]
        out = await self._run("我們今天討論陰陽五行。")
        self.assertEqual(out[ZH], "我们今天讨论陰陽五行。")
        self.assertEqual(self._translated_into(), [EN, JA])


if __name__ == "__main__":
    unittest.main()
