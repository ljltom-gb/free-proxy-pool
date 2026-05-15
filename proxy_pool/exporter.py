from __future__ import annotations

import base64
import json
import logging
import time
from pathlib import Path
from typing import Iterable

from .models import Proxy
from .utils import resolve_path

logger = logging.getLogger("proxy_pool")


def _filter_for_export(proxies: Iterable[Proxy], max_export: int) -> list[Proxy]:
    items = [p for p in proxies if p.alive]
    items.sort(key=lambda p: p.latency_ms if p.latency_ms > 0 else 1 << 30)
    if max_export and max_export > 0:
        items = items[:max_export]
    return items


def _export_plain(items: list[Proxy], out_dir: Path) -> Path:
    path = out_dir / "proxies.txt"
    lines = [p.to_url() for p in items]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def _export_json(items: list[Proxy], out_dir: Path) -> Path:
    path = out_dir / "proxies.json"
    payload = {
        "updated_at": int(time.time()),
        "count": len(items),
        "proxies": [p.to_dict() for p in items],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _export_v2rayn(items: list[Proxy], out_dir: Path) -> Path:
    path = out_dir / "v2rayn.txt"
    lines = [p.to_url() for p in items]
    blob = "\n".join(lines)
    encoded = base64.b64encode(blob.encode("utf-8")).decode("ascii")
    path.write_text(encoded, encoding="utf-8")
    return path


def _clash_node(p: Proxy, idx: int) -> dict | None:
    name = f"{p.protocol.upper()}-{idx:03d}-{p.host}:{p.port}({p.latency_ms}ms)"
    if p.protocol in ("http", "https"):
        node = {
            "name": name,
            "type": "http",
            "server": p.host,
            "port": p.port,
            "tls": p.protocol == "https",
            "skip-cert-verify": True,
        }
    elif p.protocol in ("socks5", "socks4"):
        node = {
            "name": name,
            "type": "socks5",
            "server": p.host,
            "port": p.port,
            "udp": True,
        }
    else:
        return None
    if p.username:
        node["username"] = p.username
    if p.password:
        node["password"] = p.password
    return node


def _export_clash(items: list[Proxy], out_dir: Path) -> Path:
    path = out_dir / "clash.yaml"
    nodes: list[dict] = []
    for i, p in enumerate(items, 1):
        n = _clash_node(p, i)
        if n:
            nodes.append(n)

    names = [n["name"] for n in nodes]
    config = {
        "port": 7890,
        "socks-port": 7891,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "info",
        "proxies": nodes,
        "proxy-groups": [
            {
                "name": "Auto",
                "type": "url-test",
                "proxies": names or ["DIRECT"],
                "url": "https://www.gstatic.com/generate_204",
                "interval": 300,
            },
            {
                "name": "Select",
                "type": "select",
                "proxies": ["Auto", "DIRECT"] + names,
            },
        ],
        "rules": [
            "DOMAIN-SUFFIX,local,DIRECT",
            "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
            "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
            "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
            "GEOIP,CN,DIRECT",
            "MATCH,Select",
        ],
    }
    try:
        import yaml
        text = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
    except Exception:
        text = json.dumps(config, ensure_ascii=False, indent=2)
    path.write_text(text, encoding="utf-8")
    return path


def _export_surge(items: list[Proxy], out_dir: Path) -> Path:
    path = out_dir / "surge.conf"
    lines = ["[Proxy]"]
    for i, p in enumerate(items, 1):
        name = f"{p.protocol.upper()}-{i:03d}"
        if p.protocol == "http":
            entry = f"{name} = http, {p.host}, {p.port}"
        elif p.protocol == "https":
            entry = f"{name} = https, {p.host}, {p.port}, skip-cert-verify=true"
        elif p.protocol in ("socks5", "socks4"):
            entry = f"{name} = socks5, {p.host}, {p.port}"
        else:
            continue
        if p.username and p.password:
            entry += f", username={p.username}, password={p.password}"
        lines.append(entry)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class Exporter:
    def __init__(self, cfg: dict):
        ecfg = cfg.get("exporter", {}) or {}
        self.out_dir: Path = resolve_path(ecfg.get("output_dir", "output"))
        self.out_dir.mkdir(parents=True, exist_ok=True)
        formats = ecfg.get("formats") or {}
        self.formats = {
            "plain": bool(formats.get("plain", True)),
            "json": bool(formats.get("json", True)),
            "v2rayn": bool(formats.get("v2rayn", True)),
            "clash": bool(formats.get("clash", True)),
            "surge": bool(formats.get("surge", True)),
        }
        self.max_export: int = int(ecfg.get("max_export", 0) or 0)

    def export(self, proxies: Iterable[Proxy]) -> dict[str, str]:
        items = _filter_for_export(proxies, self.max_export)
        out: dict[str, str] = {}
        if self.formats["plain"]:
            out["plain"] = str(_export_plain(items, self.out_dir))
        if self.formats["json"]:
            out["json"] = str(_export_json(items, self.out_dir))
        if self.formats["v2rayn"]:
            out["v2rayn"] = str(_export_v2rayn(items, self.out_dir))
        if self.formats["clash"]:
            out["clash"] = str(_export_clash(items, self.out_dir))
        if self.formats["surge"]:
            out["surge"] = str(_export_surge(items, self.out_dir))
        logger.info(f"导出完成,共 {len(items)} 个代理,文件: {list(out.keys())}")
        return out
