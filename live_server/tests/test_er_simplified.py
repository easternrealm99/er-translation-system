"""Offline regressions for the observed cmn-Hans-CN -> Traditional bug."""
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.text_script import normalize_source_script, should_force_traditional, to_simplified
from app.scribe_manager import SCRIBE_MANAGERS
import app.translation_service as ts


class SimplifiedSourceTest(unittest.TestCase):
    def test_mandarin_function_words_use_me_without_rewriting_yao(self):
        self.assertEqual(
            to_simplified('什幺 怎幺 这幺 那幺 多幺 要幺；幺正、幺九、幺妹、幺'),
            '什么 怎么 这么 那么 多么 要么；幺正、幺九、幺妹、幺',
        )
        self.assertEqual(normalize_source_script('什幺变化', 'cmn-Hans-CN'), '什么变化')
        self.assertEqual(normalize_source_script('什幺', 'ja-JP'), '什幺')

    def test_explicit_script_and_japanese(self):
        for code in ('cmn-Hans-CN', 'zh-Hans', 'zh-CN', 'zh-SG'):
            with self.subTest(code=code):
                self.assertFalse(should_force_traditional(code))
                self.assertEqual(normalize_source_script('萬物與規律', code), '万物与规律')
        self.assertEqual(normalize_source_script('万物与规律', 'cmn-Hant-TW'), '萬物與規律')
        for code in ('ja-JP', 'jpn'):
            self.assertEqual(normalize_source_script('東京都美術館', code), '東京都美術館')
        self.assertEqual(normalize_source_script('芸術について', 'cmn-Hans-CN'), '芸術について')

    def test_stt_partials_and_commits_respect_script(self):
        for provider in ('gemini', 'elevenlabs'):
            manager = SCRIBE_MANAGERS[provider]('er-test', None, language_code='cmn-Hans-CN')
            manager.seg_start_time = datetime.now(timezone.utc)
            for partial in (True, False):
                segment = manager._build_transcription('萬物與規律', partial, manager.seg_start_time)
                self.assertEqual(segment['text'], '万物与规律')
                self.assertEqual(segment['partial'], partial)


class CorrectedSourceTest(unittest.IsolatedAsyncioTestCase):
    async def test_model_correction_is_simplified_but_manual_edit_is_preserved(self):
        translator = MagicMock()
        translator.correct = AsyncMock(return_value='萬物與規律')
        mocks = {
            'get_session_ai_provider': AsyncMock(return_value=''),
            'get_translator': MagicMock(return_value=translator),
            'get_session_languages': AsyncMock(return_value=[]),
            'get_text_dictionary': AsyncMock(return_value=[]),
            'get_keywords_and_locked': AsyncMock(return_value=({}, [])),
            'get_session_translate_tone': AsyncMock(return_value=''),
            'get_session_scribe_language': AsyncMock(return_value='cmn-Hans-CN'),
            'get_glossary': AsyncMock(return_value=[]),
            'rerank_keywords': AsyncMock(),
        }
        with ExitStack() as stack:
            for name, mock in mocks.items(): stack.enter_context(patch.object(ts, name, mock))
            for partial in (True, False):
                out = await ts.translate_transcription('er-test', {'text':'万物与规律', 'partial':partial}, {}, None, False)
                self.assertEqual(out['result']['corrected'], '万物与规律')
            out = await ts.translate_transcription('er-test', {'text':'万物与规律'}, {}, None, False, corrected_override='萬物與規律')
            self.assertEqual(out['result']['corrected'], '萬物與規律')
