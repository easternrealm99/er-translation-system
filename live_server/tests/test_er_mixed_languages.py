import json
import unittest
from unittest.mock import patch

from app.scribe_manager import GeminiScribeManager, SCRIBE_SETTINGS


class SetupSocket:
    def __init__(self):
        self.sent = []

    async def send(self, message):
        self.sent.append(json.loads(message))

    async def recv(self):
        return '{"setupComplete": {}}'


class MixedLanguageHintsTest(unittest.IsolatedAsyncioTestCase):
    async def test_auto_prefers_three_languages_and_keeps_pinned_terms(self):
        codes = ['cmn-Hans-CN', 'ja-JP', 'en-US']
        manager = GeminiScribeManager('test', lambda *_: None, keyterms=['Eastern Realm'])
        ws = SetupSocket()
        with patch.dict(SCRIBE_SETTINGS, GEMINI_AUTO_LANGUAGE_CODES=codes):
            await manager._handshake(ws)
        config = ws.sent[0]['setup']['inputAudioTranscription']
        self.assertEqual(config['languageCodes'], codes)
        self.assertEqual(config['customVocabulary'], ['Eastern Realm'])
        self.assertEqual(manager.language_code, '')

    async def test_manual_language_overrides_auto_hints(self):
        manager = GeminiScribeManager('test', lambda *_: None, language_code='ja-JP')
        ws = SetupSocket()
        with patch.dict(SCRIBE_SETTINGS, GEMINI_AUTO_LANGUAGE_CODES=['cmn-Hans-CN','ja-JP','en-US']):
            await manager._handshake(ws)
        self.assertEqual(ws.sent[0]['setup']['inputAudioTranscription']['languageCodes'], ['ja-JP'])

    async def test_empty_hints_preserve_unrestricted_auto(self):
        manager = GeminiScribeManager('test', lambda *_: None)
        ws = SetupSocket()
        with patch.dict(SCRIBE_SETTINGS, GEMINI_AUTO_LANGUAGE_CODES=[]):
            await manager._handshake(ws)
        self.assertEqual(ws.sent[0]['setup']['inputAudioTranscription']['languageCodes'], [])


if __name__ == '__main__':
    unittest.main()
