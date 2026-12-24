"""登录失败限流（进程内、滑动窗口）。单进程部署足够；多进程需换成共享存储。"""

import time
from collections import defaultdict, deque

from app.config import settings

_failures: dict[str, deque[float]] = defaultdict(deque)


def _prune(key: str, now: float) -> deque[float]:
    q = _failures[key]
    while q and now - q[0] > settings.login_window_seconds:
        q.popleft()
    return q


def is_blocked(key: str) -> bool:
    return len(_prune(key, time.monotonic())) >= settings.login_max_failures


def record_failure(key: str) -> None:
    now = time.monotonic()
    _prune(key, now).append(now)


def reset(key: str) -> None:
    _failures.pop(key, None)


def clear_all() -> None:
    _failures.clear()
