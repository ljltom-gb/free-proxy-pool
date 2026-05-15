"""多线程代理测速与连通性测试。

对每个代理依次/并发请求一组测试 URL,记录最低延迟。
fail_fast=true 时,任意一个 URL 通过即视为可用,提早返回。
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable

import requests

from .models import Proxy
from .utils import default_headers

logger = logging.getLogger("proxy_pool")


class Tester:
    def __init__(self, cfg: dict):
        tcfg = cfg.get("tester", {}) or {}
        self.test_urls: list[str] = list(tcfg.get("test_urls") or [
            "https://www.google.com/generate_204",
            "https://www.cloudflare.com/cdn-cgi/trace",
        ])
        self.timeout: float = float(tcfg.get("timeout", 8))
        self.max_latency_ms: int = int(tcfg.get("max_latency_ms", 3000))
        self.workers: int = int(tcfg.get("workers", 200))
        self.fail_fast: bool = bool(tcfg.get("fail_fast", True))
        self.expected_status: tuple[int, ...] = tuple(tcfg.get("expected_status") or (200, 204))
        self.verify_ssl: bool = bool(tcfg.get("verify_ssl", False))

    def _test_one(self, proxy: Proxy) -> Proxy:
        """对单个代理执行测试,就地修改 proxy.alive / latency_ms / last_checked。"""
        proxies = proxy.to_requests_proxies()
        best_latency = -1
        ok = False

        for url in self.test_urls:
            start = time.perf_counter()
            try:
                resp = requests.get(
                    url,
                    proxies=proxies,
                    timeout=self.timeout,
                    headers=default_headers(),
                    verify=self.verify_ssl,
                    allow_redirects=False,
                )
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                if resp.status_code in self.expected_status:
                    if best_latency < 0 or elapsed_ms < best_latency:
                        best_latency = elapsed_ms
                    ok = True
                    if self.fail_fast:
                        break
            except Exception:
                continue

        proxy.last_checked = time.time()
        if ok and 0 <= best_latency <= self.max_latency_ms:
            proxy.alive = True
            proxy.latency_ms = best_latency
        else:
            proxy.alive = False
            proxy.latency_ms = best_latency if best_latency > 0 else -1
        return proxy

    def test_all(self, proxies: Iterable[Proxy]) -> list[Proxy]:
        items = list(proxies)
        if not items:
            return []

        logger.info(f"开始测试 {len(items)} 个代理,workers={self.workers}, timeout={self.timeout}s")
        t0 = time.time()
        alive: list[Proxy] = []
        done = 0
        total = len(items)

        with ThreadPoolExecutor(max_workers=max(1, min(self.workers, total))) as ex:
            futures = {ex.submit(self._test_one, p): p for p in items}
            for fut in as_completed(futures):
                done += 1
                try:
                    p = fut.result()
                    if p.alive:
                        alive.append(p)
                except Exception as e:
                    logger.debug(f"测试任务异常: {e}")
                if done % 200 == 0 or done == total:
                    logger.info(f"进度 {done}/{total} 存活 {len(alive)}")

        elapsed = time.time() - t0
        logger.info(f"测试完成,用时 {elapsed:.1f}s,存活 {len(alive)}/{total}")
        alive.sort(key=lambda p: p.latency_ms if p.latency_ms > 0 else 1 << 30)
        return alive
