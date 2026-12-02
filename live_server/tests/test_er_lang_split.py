"""ER: cut the open segment where the speech switches language (app/er_lang_split.py)."""
import asyncio
import unittest
from unittest.mock import patch

from app import er_lang_split, scribe_manager
from app.er_lang_split import find_switch
from app.scribe_manager import SCRIBE_MANAGERS


class FindSwitchTest(unittest.TestCase):
    def assertCut(self, text, at):
        self.assertEqual(find_switch(text), text.index(at) if at else 0, text)

    def test_switches_that_form_a_sentence_are_cut(self):
        # From the 2026-12-02 live test: three people answering each other.
        self.assertCut("这件作品是什么时候的？ 江户时代的物です。 Really? It looks so modern.", " Really")
        self.assertCut("对。そうです。Right. 谢谢。ありがとうございます。", "そうです")
        self.assertCut("This piece was made in Edo period. 这是江户时代的作品。", " 这是")
        # Still speaking: the new language already has about four words.
        self.assertCut("我觉得这个很好，Really nice work everyone", "Really")

    def test_embedded_words_and_lead_ins_are_not_cut(self):
        for text in (
            "我们这个项目的 deadline 是下周。",
            "我们这个项目的deadline，是下周。",
            "这个叫做 wabi-sabi，是日本的美学。",
            "他说：Thank you very much.",
            "OK，我们现在开始来说一下。",
            "嗯，そうですね、いい作品です。",
            "我觉得这个很好，Really nice",  # not yet a sentence
            "東京国立博物館。陰陽五行。",  # kanji shared by Chinese and Japanese
            "Good afternoon everyone, welcome to our exhibition.",
        ):
            self.assertCut(text, None)


class LanguageSplitManagerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        for target, name, value in (
            (scribe_manager, "_MAX_SEGMENT_SECS", 25.0),
            (scribe_manager, "_MIN_COMMIT_WORDS", 6),
            (scribe_manager, "_COMMIT_TIMEOUT_SECS", 0.05),
            (er_lang_split, "ENABLED", True),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.out: list[dict] = []
        self.m = SCRIBE_MANAGERS["gemini"]("room", lambda _sid, t: self.out.append(t))
        self.m.partial_interval = 0
        self.addAsyncCleanup(self.m.stop)

    def commits(self):
        return [t for t in self.out if not t["partial"]]

    async def test_one_provider_turn_becomes_one_segment_per_language(self):
        turn = ["这件作品是什么时候的？",
                "这件作品是什么时候的？ 江戸時代のものです。",
                "这件作品是什么时候的？ 江戸時代のものです。 Really? It looks"]
        for text in turn:
            await self.m.handle_transcript(text, True)
        # Committed while still speaking: the earlier speakers' lines need not wait.
        self.assertEqual([c["text"] for c in self.commits()], ["这件作品是什么时候的？", "江戸時代のものです。"])
        self.assertEqual(self.out[-1]["text"], "Really? It looks")

        await self.m.handle_transcript(turn[1] + " Really? It looks so modern.", False)
        await asyncio.sleep(0.1)  # the short English tail is held, then flushed
        commits = self.commits()
        self.assertEqual([c["text"] for c in commits],
                         ["这件作品是什么时候的？", "江戸時代のものです。", "Really? It looks so modern."])
        starts = [c["start_time"] for c in commits]
        self.assertEqual(starts, sorted(set(starts)))  # one id per segment, in order

    async def test_chinese_then_english_without_kana(self):
        head = "我觉得这个展览的布置很好，"
        for text in (head + "Really nice", head + "Really nice work everyone", head + "Really nice work everyone here"):
            await self.m.handle_transcript(text, True)
        await self.m.handle_transcript(head + "Really nice work everyone here today.", False)
        await asyncio.sleep(0.1)
        texts = [c["text"] for c in self.commits()]
        self.assertEqual(len(texts), 2, texts)
        self.assertTrue(texts[0].startswith("我觉得"))
        self.assertEqual(texts[1], "Really nice work everyone here today.")

    async def test_final_with_quick_replies_is_split(self):
        await self.m.handle_transcript("对。そうです。Right. 谢谢。ありがとうございます。", False)
        await asyncio.sleep(0.1)
        self.assertEqual([c["text"] for c in self.commits()],
                         ["对。", "そうです。", "Right.", "谢谢。", "ありがとうございます。"])
        starts = [c["start_time"] for c in self.commits()]
        self.assertEqual(starts, sorted(set(starts)))

    async def test_embedded_english_word_stays_in_its_sentence(self):
        text = "我们这个项目的 deadline 是下周，大家要抓紧时间准备。"
        await self.m.handle_transcript(text[:15], True)
        await self.m.handle_transcript(text, False)
        self.assertEqual([c["text"] for c in self.commits()], [text])

    async def test_off_keeps_upstream_behaviour(self):
        with patch.object(er_lang_split, "ENABLED", False):
            await self.m.handle_transcript("这件作品是什么时候的？ 江戸時代のものです。 Really? It looks so modern.", False)
        self.assertEqual(len(self.commits()), 1)


if __name__ == "__main__":
    unittest.main()
