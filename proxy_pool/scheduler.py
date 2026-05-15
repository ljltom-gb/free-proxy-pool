from __future__ import annotations

import logging
import threading
import time
from typing import Callable

logger = logging.getLogger("proxy_pool")


class Scheduler:
    def __init__(self, cfg: dict, job: Callable[[], None]):
        scfg = cfg.get("scheduler", {}) or {}
        self.enabled: bool = bool(scfg.get("enabled", True))
        self.interval: int = max(60, int(scfg.get("interval", 1800)))
        self.run_on_start: bool = bool(scfg.get("run_on_start", True))
        self._job = job
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _loop(self):
        if self.run_on_start:
            self._safe_run()
        while not self._stop.is_set():
            if self._stop.wait(self.interval):
                break
            self._safe_run()

    def _safe_run(self):
        try:
            t0 = time.time()
            logger.info("=== 开始一轮代理抓取/测试/导出 ===")
            self._job()
            logger.info(f"=== 本轮完成,用时 {time.time()-t0:.1f}s ===")
        except Exception as e:
            logger.exception(f"调度任务执行失败: {e}")

    def start(self):
        if not self.enabled:
            logger.info("调度器未启用,执行单次任务后退出")
            self._safe_run()
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="Scheduler", daemon=True)
        self._thread.start()
        logger.info(f"调度器已启动,间隔 {self.interval}s")

    def stop(self):
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
            logger.info("调度器已停止")

    def join_forever(self):
        if not (self._thread and self._thread.is_alive()):
            return
        try:
            while self._thread.is_alive():
                self._thread.join(timeout=1)
        except KeyboardInterrupt:
            logger.info("收到中断信号,正在退出...")
            self.stop()
