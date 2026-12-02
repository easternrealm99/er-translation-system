"""ER source-first: the speaker's words reach the stage before their translation.

With ER_SOURCE_FIRST on, every partial also goes out at once as source-only text
(flow_only), published on SSE as `source_partial` to clients that ask with source=1.
Off (the default), upstream behaviour is unchanged; the upstream tests cover that.
"""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import app
import app.translation_service as translation_service
from app import er_stage

from tests.test_sse_heartbeat import _Clock, _PubSub, _Request
from tests.test_translation_lanes import _Lanes, _segment


class SourceFirstLanesTest(unittest.IsolatedAsyncioTestCase):
    async def test_partial_goes_out_as_source_before_its_translation(self):
        lanes = _Lanes(translate_secs=0.1)
        with (
            patch.object(er_stage, "SOURCE_FIRST", True),
            patch.object(translation_service, "translate_transcription", lanes.translate),
        ):
            lanes.manager.start()
            lanes.submit(_segment(1.0, "first words spoken", True))
            await asyncio.sleep(0.05)
            # Source is out, translation still running.
            self.assertEqual([(d["flow_only"], d["text"]) for d in lanes.delivered],
                             [(True, "first words spoken")])
            self.assertNotIn("result", lanes.delivered[0])
            await asyncio.sleep(0.1)
            await lanes.manager.stop()
        self.assertEqual(lanes.delivered[1]["result"]["translated"], {"en": "first words spoken"})
        self.assertNotIn("flow_only", lanes.delivered[1])

    async def test_commits_are_not_duplicated_as_source(self):
        lanes = _Lanes()
        with (
            patch.object(er_stage, "SOURCE_FIRST", True),
            patch.object(translation_service, "translate_transcription", lanes.translate),
        ):
            lanes.manager.start()
            lanes.submit(_segment(1.0, "a finished line", False))
            await asyncio.sleep(0.05)
            await lanes.manager.stop()
        self.assertEqual([d.get("flow_only") for d in lanes.delivered], [None])


class _Pipe:
    def __getattr__(self, name):
        return lambda *a, **k: self

    async def execute(self):
        return [[], None, None, True, True]


class SourcePartialPublishTest(unittest.IsolatedAsyncioTestCase):
    async def _process(self, source_first: bool):
        publish = AsyncMock()
        with (
            patch.object(er_stage, "SOURCE_FIRST", source_first),
            patch.object(app, "redis_client", SimpleNamespace(pipeline=lambda: _Pipe())),
            patch.object(app, "sio", SimpleNamespace(emit=AsyncMock())),
            patch.object(app, "_publish_transcription_update", publish),
            patch.object(app, "get_youtube_start_time", AsyncMock(return_value=None)),
            patch.dict(app.active_scribe_managers, {}, clear=True),
            patch.dict(app._partial_last_emit_started, {}, clear=True),
            patch.dict(app._partial_debounce_tasks, {}, clear=True),
        ):
            await app._process_transcription_update(
                "test-room",
                {"start_time": 1.0, "end_time": 1.5, "partial": True, "flow_only": True, "text": "今天"},
            )
        return publish

    async def test_flow_only_is_published_as_source_partial(self):
        publish = await self._process(True)
        payload = publish.await_args.args[1]
        self.assertEqual(payload["__sse_event"], "source_partial")
        self.assertEqual(payload["text"], "今天")

    async def test_off_keeps_upstream_behaviour(self):
        (await self._process(False)).assert_not_awaited()


class SourcePartialStreamTest(unittest.IsolatedAsyncioTestCase):
    async def _stream(self, send_source_partial: bool) -> list[str]:
        clock = _Clock()
        source = {"__sse_event": "source_partial", "start_time": 2.0, "partial": True,
                  "flow_only": True, "text": "今天"}
        final = {"start_time": 1.0, "partial": False, "text": "done"}
        pubsub = _PubSub(clock, [{"data": json.dumps(source)}, {"data": json.dumps(final)}], step=1)
        with (
            patch.object(app, "time", SimpleNamespace(monotonic=clock.monotonic, time=clock.time)),
            patch.object(app, "redis_client", SimpleNamespace(pubsub=lambda: pubsub)),
            patch.object(app, "_viewer_presence_op", AsyncMock(return_value=1)),
            patch.object(app, "_emit_viewer_count", AsyncMock()),
        ):
            stream = app._session_sse_stream(_Request(), "room", None,
                                             send_source_partial=send_source_partial)
            out = [await anext(stream) for _ in range(3 if send_source_partial else 2)]
            await stream.aclose()
        return out[1:]  # skip the retry line

    async def test_stage_gets_source_partial_without_an_event_id(self):
        source, final = await self._stream(True)
        self.assertTrue(source.startswith("event: source_partial\n"))
        self.assertNotIn("__sse_event", source)
        self.assertIn("event: transcription_update", final)

    async def test_audience_page_never_sees_it(self):
        (only,) = await self._stream(False)
        self.assertIn("event: transcription_update", only)


if __name__ == "__main__":
    unittest.main()
