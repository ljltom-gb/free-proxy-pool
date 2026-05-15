from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Iterable

from .models import Proxy
from .utils import resolve_path


class ProxyStore:
    def __init__(self, path: str | Path = "data/proxies.json"):
        self.path: Path = resolve_path(str(path))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._proxies: dict[str, Proxy] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            for item in data:
                p = Proxy(**{k: v for k, v in item.items() if k in Proxy.__dataclass_fields__})
                self._proxies[p.key] = p
        except (json.JSONDecodeError, TypeError, OSError):
            self._proxies = {}

    def upsert_many(self, items: Iterable[Proxy]) -> int:
        added = 0
        with self._lock:
            for p in items:
                if p.key not in self._proxies:
                    added += 1
                self._proxies[p.key] = p
        return added

    def replace_all(self, items: Iterable[Proxy]) -> None:
        with self._lock:
            self._proxies = {p.key: p for p in items}

    def all(self) -> list[Proxy]:
        with self._lock:
            return list(self._proxies.values())

    def alive(self) -> list[Proxy]:
        with self._lock:
            return [p for p in self._proxies.values() if p.alive]

    def save(self) -> None:
        with self._lock:
            data = [p.to_dict() for p in self._proxies.values()]
        tmp = self.path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        tmp.replace(self.path)

    def __len__(self) -> int:
        with self._lock:
            return len(self._proxies)
