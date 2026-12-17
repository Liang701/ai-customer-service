"""Single-process abuse and cost guards. Replace with a shared limiter at deployment."""

import time
from collections import defaultdict, deque

WINDOW = 60.0
MAX_MESSAGES = 30
MAX_DAILY_CALLS = 100
_events: dict[str, deque[float]] = defaultdict(deque)


def check_message(visitor: str, conversation: str, content: str) -> str | None:
    now = time.time()
    bucket = _events[visitor]
    while bucket and bucket[0] <= now - WINDOW:
        bucket.popleft()
    if len(bucket) >= MAX_MESSAGES:
        return "发送过于频繁，请稍后再试。"
    bucket.append(now)
    return None
