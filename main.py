from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from proxy_pool.exporter import Exporter
from proxy_pool.scheduler import Scheduler
from proxy_pool.scraper import Scraper
from proxy_pool.server import SubscriptionServer
from proxy_pool.storage import ProxyStore
from proxy_pool.tester import Tester
from proxy_pool.utils import load_config, resolve_path, setup_logging


def build_pipeline(cfg: dict, store: ProxyStore, scraper: Scraper, tester: Tester, exporter: Exporter):
    def run_once():
        fetched = scraper.fetch_all()
        if not fetched:
            logger = __import__("logging").getLogger("proxy_pool")
            logger.warning("本轮未抓到任何代理,跳过测试")
            return
        alive = tester.test_all(fetched)
        store.replace_all(alive)
        store.save()
        exporter.export(alive)
    return run_once


def cmd_run(cfg: dict, args):
    logger = setup_logging(cfg)
    store_path = str(resolve_path((cfg.get("storage") or {}).get("path", "data/proxies.json")))
    store = ProxyStore(store_path)
    scraper = Scraper(cfg)
    tester = Tester(cfg)
    exporter = Exporter(cfg)
    server = SubscriptionServer(cfg)

    job = build_pipeline(cfg, store, scraper, tester, exporter)
    server.start()

    if args.once:
        logger.info("单次运行模式 (--once)")
        job()
        if server.enabled:
            logger.info("单次任务完成,订阅服务保持运行 (Ctrl+C 退出)")
            try:
                while True:
                    time.sleep(60)
            except KeyboardInterrupt:
                pass
            finally:
                server.stop()
        return

    scheduler = Scheduler(cfg, job)
    scheduler.start()
    try:
        scheduler.join_forever()
    finally:
        server.stop()


def cmd_export(cfg: dict, args):
    setup_logging(cfg)
    store_path = str(resolve_path((cfg.get("storage") or {}).get("path", "data/proxies.json")))
    store = ProxyStore(store_path)
    exporter = Exporter(cfg)
    items = store.alive()
    if not items:
        print("当前存储中没有存活代理,请先运行 python main.py run --once")
        sys.exit(1)
    out = exporter.export(items)
    for fmt, p in out.items():
        print(f"{fmt:8s} -> {p}")


def cmd_test(cfg: dict, args):
    setup_logging(cfg)
    store_path = str(resolve_path((cfg.get("storage") or {}).get("path", "data/proxies.json")))
    store = ProxyStore(store_path)
    items = store.all()
    if not items:
        print("存储为空,请先 run --once")
        sys.exit(1)
    tester = Tester(cfg)
    alive = tester.test_all(items)
    store.replace_all(alive)
    store.save()
    print(f"测试完成,存活 {len(alive)}/{len(items)}")


def main():
    parser = argparse.ArgumentParser(
        prog="free-proxy",
        description="免费代理 IP 抓取 / 测速 / 订阅生成 一站式工具",
    )
    parser.add_argument("-c", "--config", default="config.yaml", help="配置文件路径")
    sub = parser.add_subparsers(dest="cmd")

    p_run = sub.add_parser("run", help="抓取+测试+导出+订阅服务 (默认按调度循环)")
    p_run.add_argument("--once", action="store_true", help="只跑一轮,不循环")

    sub.add_parser("export", help="基于现有数据重新导出订阅文件")
    sub.add_parser("test", help="对存储中的代理重新测速")

    args = parser.parse_args()
    if not args.cmd:
        args.cmd = "run"
        args.once = False

    cfg_path = Path(args.config)
    if not cfg_path.is_absolute():
        cfg_path = resolve_path(args.config)
    if not cfg_path.exists():
        print(f"配置文件不存在: {cfg_path}", file=sys.stderr)
        sys.exit(2)
    cfg = load_config(str(cfg_path))

    if args.cmd == "run":
        cmd_run(cfg, args)
    elif args.cmd == "export":
        cmd_export(cfg, args)
    elif args.cmd == "test":
        cmd_test(cfg, args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
