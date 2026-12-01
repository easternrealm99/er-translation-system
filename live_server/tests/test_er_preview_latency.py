"""ER can refresh previews sooner without dropping final captions."""
import asyncio
import unittest
from unittest.mock import patch

import app.translation_service as ts


class PreviewLatencyTest(unittest.IsolatedAsyncioTestCase):
    async def test_preview_can_arrive_while_previous_final_is_still_running(self):
        final_started = asyncio.Event()
        release_final = asyncio.Event()
        preview_delivered = asyncio.Event()
        delivered = []

        async def load(*args, **kwargs):
            return {}

        async def translate(sid, data, *args, **kwargs):
            if not data['partial']:
                final_started.set()
                await release_final.wait()
            return data

        async def deliver(sid, data):
            delivered.append(data)
            if data['partial']:
                preview_delivered.set()

        manager = ts.TranslationQueueManager(deliver, load)
        with patch.object(ts, '_PARTIAL_PARK_MAX_SECS', 0.02), patch.object(ts, 'translate_transcription', translate):
            manager.start()
            try:
                manager.submit('room', {'text':'上一句结束', 'partial':False, 'start_time':1}, None)
                await final_started.wait()
                manager.submit('room', {'text':'下一句已经开始', 'partial':True, 'start_time':2}, None)
                await asyncio.wait_for(preview_delivered.wait(), 1)
                self.assertEqual([d['partial'] for d in delivered], [True])
            finally:
                release_final.set()
                await manager.stop()
        self.assertEqual(sorted(d['start_time'] for d in delivered), [1,2])
        self.assertEqual(sum(not d['partial'] for d in delivered), 1)

    def test_three_character_term_can_start_a_preview_without_repeating_identical_text(self):
        manager = ts.TranslationQueueManager(None, None)
        data = {'text':'道德经', 'partial':True, 'start_time':1}
        with patch.object(ts, '_MIN_PARTIAL_DELTA_CHARS', 2):
            self.assertEqual(manager.classify(data), ts.GATE_DISPATCH)
            self.assertEqual(manager.classify(data), ts.GATE_FLOW_ONLY)
            self.assertEqual(manager.classify(dict(data,text='道德经第一章')), ts.GATE_DISPATCH)


if __name__ == '__main__':
    unittest.main()
