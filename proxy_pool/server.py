from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .utils import resolve_path

logger = logging.getLogger("proxy_pool")


def _build_handler(output_dir: Path):
    file_map = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/plain": ("proxies.txt", "text/plain; charset=utf-8"),
        "/txt": ("proxies.txt", "text/plain; charset=utf-8"),
        "/json": ("proxies.json", "application/json; charset=utf-8"),
        "/v2rayn": ("v2rayn.txt", "text/plain; charset=utf-8"),
        "/clash": ("clash.yaml", "text/yaml; charset=utf-8"),
        "/surge": ("surge.conf", "text/plain; charset=utf-8"),
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            logger.debug("HTTP %s - %s", self.address_string(), format % args)

        def do_GET(self):  # noqa: N802
            path = urlparse(self.path).path or "/"
            if path == "/" or path == "/index.html":
                self._serve_index()
                return
            if path == "/health":
                body = json.dumps({"ok": True}).encode("utf-8")
                self._respond(200, "application/json; charset=utf-8", body)
                return
            mapping = file_map.get(path)
            if not mapping:
                self._respond(404, "text/plain; charset=utf-8", b"Not Found")
                return
            filename, mime = mapping
            file_path = output_dir / filename
            if not file_path.exists():
                self._respond(503, "text/plain; charset=utf-8", b"Not generated yet")
                return
            try:
                data = file_path.read_bytes()
            except OSError as e:
                self._respond(500, "text/plain; charset=utf-8", str(e).encode("utf-8"))
                return
            self._respond(200, mime, data)

        def _serve_index(self):
            available = []
            for url_path, (fname, _mime) in file_map.items():
                if url_path == "/":
                    continue
                if (output_dir / fname).exists():
                    available.append((url_path, fname))
            rows = "\n".join(
                f'<li><a href="{u}">{u}</a> <span style="color:#888">({f})</span></li>'
                for u, f in available
            ) or "<li><em>尚未生成,请等待第一轮抓取完成</em></li>"
            html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Free Proxy Pool</title>
<style>
body{{font-family:-apple-system,Segoe UI,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#222}}
h1{{margin-bottom:0.2em}}
.hint{{color:#666;font-size:14px}}
ul{{line-height:1.9}}
code{{background:#f3f3f3;padding:2px 6px;border-radius:4px}}
</style></head>
<body>
<h1>Free Proxy Pool</h1>
<p class="hint">本地代理订阅服务。复制以下任一链接到客户端订阅:</p>
<ul>{rows}</ul>
<p class="hint">客户端示例:</p>
<ul>
<li>Clash: <code>http://&lt;host&gt;:&lt;port&gt;/clash</code></li>
<li>V2rayN: <code>http://&lt;host&gt;:&lt;port&gt;/v2rayn</code></li>
<li>Shadowrocket / 通用 base64: <code>/v2rayn</code></li>
<li>纯文本: <code>/plain</code></li>
</ul>
</body></html>"""
            self._respond(200, "text/html; charset=utf-8", html.encode("utf-8"))

        def _respond(self, code: int, mime: str, body: bytes):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    return Handler


class SubscriptionServer:
    def __init__(self, cfg: dict):
        scfg = cfg.get("server", {}) or {}
        ecfg = cfg.get("exporter", {}) or {}
        self.enabled: bool = bool(scfg.get("enabled", True))
        self.host: str = str(scfg.get("host", "0.0.0.0"))
        self.port: int = int(scfg.get("port", 8765))
        self.output_dir: Path = resolve_path(ecfg.get("output_dir", "output"))
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self):
        if not self.enabled:
            logger.info("订阅服务未启用 (server.enabled=false)")
            return
        if self._thread and self._thread.is_alive():
            return
        handler_cls = _build_handler(self.output_dir)
        self._httpd = ThreadingHTTPServer((self.host, self.port), handler_cls)
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="SubscriptionServer", daemon=True
        )
        self._thread.start()
        logger.info(f"订阅服务已启动: http://{self.host}:{self.port}/")

    def stop(self):
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
            logger.info("订阅服务已停止")
