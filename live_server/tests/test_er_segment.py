"""ER: an unfinished sentence is not committed on its own when the speaker pauses."""
import asyncio
import unittest
from unittest.mock import patch

from app import er_lang_split, er_segment, scribe_manager
from app.scribe_manager import SCRIBE_MANAGERS


class HoldUnfinishedTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        for target, name, value in (
            (scribe_manager, "_MAX_SEGMENT_SECS", 25.0),
            (scribe_manager, "_MIN_COMMIT_WORDS", 6),
            (scribe_manager, "_COMMIT_TIMEOUT_SECS", 0.1),
            (er_lang_split, "ENABLED", True),
            (er_segment, "HOLD_UNFINISHED", True),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.out: list[dict] = []
        self.m = SCRIBE_MANAGERS["gemini"]("room", lambda _sid, t: self.out.append(t))
        self.m.partial_interval = 0
        self.addAsyncCleanup(self.m.stop)

    def commits(self):
        return [t["text"] for t in self.out if not t["partial"]]

    async def test_pause_mid_sentence_joins_the_rest(self):
        # 2026-12-02 live test: one sentence, a pause after 以后呢.
        await self.m.handle_transcript("我把 microphone 打开以后呢", False)
        self.assertEqual(self.commits(), [])
        self.assertTrue(self.out[-1]["partial"])  # still on screen while waiting
        await self.m.handle_transcript("然后他就开始说话。", False)
        self.assertEqual(self.commits(), ["我把 microphone 打开以后呢然后他就开始说话。"])

    async def test_finished_sentence_commits_at_once(self):
        await self.m.handle_transcript("说话的时候，然后下面就同时出现这个，对吧？", False)
        self.assertEqual(len(self.commits()), 1)

    async def test_language_change_still_closes_the_unfinished_part(self):
        await self.m.handle_transcript("As the evidence began to accumulate, experts from the zoo", False)
        await self.m.handle_transcript("日本語話そう。", False)
        await asyncio.sleep(0.2)
        self.assertEqual(self.commits(), ["As the evidence began to accumulate, experts from the zoo",
                                          "日本語話そう。"])

    async def test_nobody_continues_then_it_commits_after_the_timeout(self):
        await self.m.handle_transcript("就是比方说我们内部开会的时候用这个软件", False)
        self.assertEqual(self.commits(), [])
        await asyncio.sleep(0.2)
        self.assertEqual(self.commits(), ["就是比方说我们内部开会的时候用这个软件"])

    async def test_off_keeps_upstream_behaviour(self):
        with patch.object(er_segment, "HOLD_UNFINISHED", False):
            await self.m.handle_transcript("我把 microphone 打开以后呢", False)
        self.assertEqual(self.commits(), ["我把 microphone 打开以后呢"])


if __name__ == "__main__":
    unittest.main()
