import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


class RateLimiter:
    """محدودیت تعداد درخواست در یک بازهٔ زمانی (Sliding Window) برای هر IP.

    - check(): اگر سقف مجاز پر شده باشد، پاسخ 429 Too Many Requests برمی‌گرداند.
    - hit(): یک درخواست (یا یک تلاش ناموفق) را ثبت می‌کند.
    """

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    @staticmethod
    def _key(request: Request | None, key: str | None = None) -> str:
        if key:
            return key
        return request.client.host if request is not None and request.client else "unknown"

    def _prune(self, hits: deque, now: float) -> None:
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()

    def check(self, request: Request | None, key: str | None = None) -> None:
        key = self._key(request, key)
        now = time.monotonic()

        with self._lock:
            hits = self._hits[key]
            self._prune(hits, now)

            if len(hits) >= self.max_requests:
                retry_after = int(self.window_seconds - (now - hits[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "تعداد درخواست‌ها بیش از حد مجاز است (Too Many Requests). "
                        f"لطفاً {retry_after} ثانیه دیگر دوباره تلاش کن."
                    ),
                    headers={"Retry-After": str(retry_after)},
                )

    def hit(self, request: Request | None, key: str | None = None) -> None:
        key = self._key(request, key)
        now = time.monotonic()

        with self._lock:
            # جلوگیری از رشد بی‌پایان حافظه
            if len(self._hits) > 10_000:
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]

            hits = self._hits[key]
            self._prune(hits, now)
            hits.append(now)
