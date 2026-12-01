import asyncio
import unittest
from email.utils import formatdate
from unittest.mock import AsyncMock, patch

import httpx

from app.translators import providers, rate_limit


URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
HEADERS = {"Authorization": "Bearer test-key"}
BODY = {"model": "test-model", "messages": []}
OK = {"choices": [{"message": {"content": "ok"}}]}


def limited(seconds="12s"):
    return httpx.Response(429, json={"error": {
        "message": "private request text must not be logged",
        "details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": seconds},
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{
                "quotaMetric": "generate_content_requests", "quotaId": "RequestsPerMinute",
                "quotaValue": "20", "subject": "private project identifier",
            }]},
        ],
    }})


class RetryDetailsTest(unittest.TestCase):
    def test_largest_hint_wins_and_only_quota_fields_are_returned(self):
        response = limited()
        response.headers["Retry-After"] = "30"
        seconds, quota = rate_limit.retry_details(response)
        self.assertEqual(seconds, 30)
        self.assertEqual(quota, [{"quotaMetric": "generate_content_requests",
                                 "quotaId": "RequestsPerMinute", "quotaValue": "20"}])

    def test_http_date_is_supported(self):
        with patch.object(rate_limit, "time", return_value=1000):
            seconds, _ = rate_limit.retry_details(httpx.Response(
                429, headers={"Retry-After": formatdate(1045, usegmt=True)}, text="busy"))
        self.assertEqual(seconds, 45)

    def test_malformed_or_nonfinite_hints_do_not_break_retries(self):
        for value in ("NaNs", "infs", "-2s", "bad", None):
            response = limited(value)
            response.headers["Retry-After"] = "garbage"
            self.assertIsNone(rate_limit.retry_details(response)[0])
        for payload in ([], None, {"error": {"details": None}}, {"error": "busy"}):
            self.assertEqual(rate_limit.retry_details(httpx.Response(429, json=payload)), (None, []))

    def test_long_delay_is_not_shortened(self):
        seconds, _ = rate_limit.retry_details(limited("86400s"))
        gate = rate_limit.Cooldown()
        with patch.object(rate_limit, "monotonic", return_value=100):
            gate.defer(seconds)
        self.assertEqual(gate.until, 86500)


class ProviderCooldownTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        rate_limit._cooldowns.clear()
        self.addCleanup(rate_limit._cooldowns.clear)

    async def test_one_429_suppresses_following_partials_and_keywords(self):
        client = AsyncMock()
        client.post.return_value = limited()
        with self.assertLogs(providers.logger, level="WARNING") as logs:
            for retries in (1, 1, 3):
                result = await providers._post_with_retry(URL, HEADERS, BODY, retries, "test", client=client)
                self.assertIsNone(result)
        self.assertEqual(client.post.await_count, 1)
        self.assertIn("RequestsPerMinute", " ".join(logs.output))
        self.assertNotIn("private", " ".join(logs.output))
        self.assertNotIn("test-key", " ".join(logs.output))

    async def test_commit_waits_then_recovers_after_cooldown(self):
        client = AsyncMock()
        client.post.side_effect = [limited("1s"), httpx.Response(200, json=OK)]
        start = asyncio.get_running_loop().time()
        with patch.object(providers, "_BASE_RETRY_DELAY", 0):
            result = await providers._post_with_retry(
                URL, HEADERS, BODY, 4, "test", client=client, max_rate_limit_wait=2)
        self.assertEqual(result, OK)
        self.assertGreaterEqual(asyncio.get_running_loop().time() - start, 1)
        self.assertEqual(client.post.await_count, 2)

    async def test_long_delay_does_not_hold_the_commit_lane(self):
        client = AsyncMock()
        client.post.return_value = limited("60s")
        with patch.object(rate_limit.asyncio, "sleep", new_callable=AsyncMock) as sleep:
            result = await providers._post_with_retry(
                URL, HEADERS, BODY, 4, "test", client=client, max_rate_limit_wait=10)
        self.assertIsNone(result)
        sleep.assert_not_awaited()
        self.assertEqual(client.post.await_count, 1)

    async def test_wait_budget_is_total_not_per_retry(self):
        client = AsyncMock()
        client.post.return_value = limited("1s")
        with patch.object(providers, "_BASE_RETRY_DELAY", 0):
            result = await providers._post_with_retry(
                URL, HEADERS, BODY, 4, "test", client=client, max_rate_limit_wait=1.5)
        self.assertIsNone(result)
        self.assertEqual(client.post.await_count, 2)

    async def test_cancellation_stops_wait_without_sending_request(self):
        rate_limit.cooldown_for(URL, HEADERS, BODY).defer(5)
        client = AsyncMock()
        task = asyncio.create_task(providers._post_with_retry(
            URL, HEADERS, BODY, 4, "test", client=client, max_rate_limit_wait=10))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        client.post.assert_not_awaited()

    async def test_cooldown_scope_includes_model_and_credentials(self):
        gate = rate_limit.cooldown_for(URL, HEADERS, BODY)
        gate.defer(10)
        self.assertIsNot(gate, rate_limit.cooldown_for(URL, HEADERS, {"model": "other"}))
        self.assertIsNot(gate, rate_limit.cooldown_for(URL, {"Authorization": "Bearer other"}, BODY))
        self.assertIs(gate, rate_limit.cooldown_for(
            "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent",
            {"x-goog-api-key": "test-key"}, {}))

    async def test_late_success_does_not_clear_active_cooldown(self):
        gate = rate_limit.Cooldown()
        with patch.object(rate_limit, "monotonic", return_value=100):
            gate.defer(10)
            gate.success()
            self.assertEqual(gate.until, 110)
            self.assertEqual(gate.strikes, 1)
        with patch.object(rate_limit, "monotonic", return_value=111):
            gate.success()
            self.assertEqual(gate.strikes, 0)

    async def test_fallback_backoff_is_bounded_and_never_shortens_cooldown(self):
        gate = rate_limit.Cooldown()
        with patch.object(rate_limit, "monotonic", return_value=100):
            self.assertEqual([gate.defer(None) for _ in range(6)], [5, 10, 20, 40, 60, 60])
            self.assertEqual(gate.defer(1), 60)

    async def test_nonretryable_error_does_not_retry(self):
        client = AsyncMock()
        client.post.return_value = httpx.Response(400, json={"error": "bad request"})
        result = await providers._post_with_retry(URL, HEADERS, BODY, 4, "test", client=client)
        self.assertIsNone(result)
        self.assertEqual(client.post.await_count, 1)


if __name__ == "__main__":
    unittest.main()
