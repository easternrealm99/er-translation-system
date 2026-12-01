"""Process-local cooldowns for provider/model quotas; no credentials in logs."""
import asyncio
import hashlib
import math
import re
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from time import monotonic, time
from urllib.parse import urlsplit


def _seconds(value):
    try:
        seconds = float(value)
        return seconds if math.isfinite(seconds) and seconds >= 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def retry_details(response):
    """Read Retry-After / Google RetryInfo, and only allowlisted quota fields.

    Never log the error message, request body or headers: they can contain
    credentials or user text. A long server delay is not capped downwards.
    """
    delays = []
    header = response.headers.get("retry-after")
    delay = _seconds(header)
    if delay is None and header:
        try:
            delay = max(0.0, parsedate_to_datetime(header).timestamp() - time())
        except (ValueError, TypeError, OverflowError):
            pass
    if delay is not None:
        delays.append(delay)
    quota = []
    try:
        error = response.json().get("error", {})
        details = error.get("details", []) if isinstance(error, dict) else []
    except (ValueError, AttributeError):
        details = []
    for detail in details if isinstance(details, list) else []:
        if not isinstance(detail, dict):
            continue
        if detail.get("@type") == "type.googleapis.com/google.rpc.RetryInfo":
            value = detail.get("retryDelay", "")
            delay = _seconds(value[:-1]) if isinstance(value, str) and value.endswith("s") else None
            if delay is not None:
                delays.append(delay)
        if detail.get("@type") == "type.googleapis.com/google.rpc.QuotaFailure":
            violations = detail.get("violations", [])
            for violation in violations if isinstance(violations, list) else []:
                if not isinstance(violation, dict):
                    continue
                fields = {}
                for key in ("quotaMetric", "quotaId", "quotaValue"):
                    value = str(violation.get(key, ""))
                    if re.fullmatch(r"[A-Za-z0-9_./:-]{1,160}", value):
                        fields[key] = value
                if fields:
                    quota.append(fields)
    return (max(delays) if delays else None), quota[:8]


@dataclass
class Cooldown:
    until: float = 0.0
    strikes: int = 0

    def defer(self, retry_after):
        self.strikes = min(self.strikes + 1, 5)
        # Without a server hint, successive 429s cool down for 5, 10, 20,
        # 40, then 60 seconds. Concurrent errors may extend, never shorten it.
        delay = max(1.0, retry_after) if retry_after is not None else min(60.0, 5.0 * 2 ** (self.strikes - 1))
        self.until = max(self.until, monotonic() + delay)
        return self.until - monotonic()

    def success(self):
        # An earlier in-flight success must not erase a newer 429's cooldown.
        if monotonic() >= self.until:
            self.strikes = 0

    async def wait(self, budget):
        deadline = monotonic() + budget
        while (remaining := self.until - monotonic()) > 0:
            if self.until > deadline:
                return False
            await asyncio.sleep(remaining)
        return True


_cooldowns = {}


def cooldown_for(url, headers, body):
    parsed = urlsplit(url)
    normalized = {k.lower(): v for k, v in headers.items()}
    credential = normalized.get("authorization", "").removeprefix("Bearer ") or normalized.get("x-goog-api-key", "")
    # Native Gemini URLs put the model in the path, chat completions in JSON.
    native_model = re.search(r"/models/([^/:]+):", parsed.path)
    model = body.get("model") or (native_model[1] if native_model else "")
    key = (parsed.netloc, str(model).removeprefix("models/"), hashlib.sha256(credential.encode()).digest())
    return _cooldowns.setdefault(key, Cooldown())
