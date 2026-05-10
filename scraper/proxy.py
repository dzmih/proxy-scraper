from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Optional


class ProxyManager:
    _BAN_STATUS_CODES: frozenset[int] = frozenset({403, 407, 429, 503})
    _BAN_KEYWORDS: tuple[str, ...] = (
        "access denied",
        "blocked",
        "captcha",
        "forbidden",
        "rate limit",
        "too many requests",
    )

    def __init__(self, proxies: list[str]) -> None:
        self._all: list[str] = [p for p in proxies if p]
        self._active: list[str] = list(self._all)
        self._banned: set[str] = set()
        self._current: Optional[str] = None

    @classmethod
    def from_file(cls, path: str | Path) -> ProxyManager:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        return cls([line.strip() for line in lines if line.strip()])

    @classmethod
    def from_env(cls, env_var: str = "PROXY_LIST") -> ProxyManager:
        raw = os.environ.get(env_var, "")
        return cls([p.strip() for p in raw.split(",") if p.strip()])

    @classmethod
    def from_config(cls, path: Optional[str]) -> Optional[ProxyManager]:
        if path:
            return cls.from_file(path)
        env_proxies = os.environ.get("PROXY_LIST", "")
        if env_proxies:
            return cls.from_env()
        return None

    def next(self) -> Optional[dict[str, str]]:
        if not self._active:
            self._active = [p for p in self._all if p not in self._banned]
        if not self._active:
            return None
        self._current = random.choice(self._active)
        return self._format(self._current)

    def ban_current(self) -> None:
        if self._current:
            self._banned.add(self._current)
            self._active = [p for p in self._active if p != self._current]
            self._current = None

    def is_banned_response(self, status: int, body: str = "") -> bool:
        if status in self._BAN_STATUS_CODES:
            return True
        lower = body.lower()
        return any(kw in lower for kw in self._BAN_KEYWORDS)

    @property
    def available(self) -> bool:
        return bool(set(self._all) - self._banned)

    @staticmethod
    def _format(proxy: str) -> dict[str, str]:
        if "://" not in proxy:
            proxy = f"http://{proxy}"
        return {"server": proxy}
