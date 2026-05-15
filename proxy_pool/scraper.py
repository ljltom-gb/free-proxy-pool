from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import requests
from bs4 import BeautifulSoup

from .models import Proxy
from .utils import default_headers


logger = logging.getLogger(__name__)


SourceFn = Callable[[requests.Session, int], list[Proxy]]


def _get(session: requests.Session, url: str, timeout: int) -> requests.Response:
    return session.get(url, headers=default_headers(), timeout=timeout)


def _parse_lines(text: str, protocol: str, source: str) -> list[Proxy]:
    out: list[Proxy] = []
    for line in text.splitlines():
        p = Proxy.parse(line.strip(), protocol=protocol, source=source)
        if p:
            out.append(p)
    return out


def src_proxyscrape(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    base = "https://api.proxyscrape.com/v2/?request=displayproxies&timeout=10000&country=all&ssl=all&anonymity=all"
    for proto in ("http", "socks4", "socks5"):
        url = f"{base}&protocol={proto}"
        try:
            r = _get(session, url, timeout)
            if r.ok:
                out.extend(_parse_lines(r.text, proto, "proxyscrape"))
        except requests.RequestException as e:
            logger.debug("proxyscrape %s failed: %s", proto, e)
    return out


def src_geonode(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    for page in range(1, 6):
        url = (
            f"https://proxylist.geonode.com/api/proxy-list?limit=500&page={page}"
            "&sort_by=lastChecked&sort_type=desc"
        )
        try:
            r = _get(session, url, timeout)
            if not r.ok:
                continue
            data = r.json()
            for item in data.get("data", []):
                ip = item.get("ip")
                port = item.get("port")
                protos = item.get("protocols") or ["http"]
                if not ip or not port:
                    continue
                for proto in protos:
                    out.append(
                        Proxy(
                            host=str(ip),
                            port=int(port),
                            protocol=str(proto).lower(),
                            country=item.get("country", ""),
                            anonymity=item.get("anonymityLevel", ""),
                            source="geonode",
                        )
                    )
            if len(data.get("data", [])) < 500:
                break
        except (requests.RequestException, ValueError) as e:
            logger.debug("geonode page %s failed: %s", page, e)
            break
    return out


def src_proxy_list_download(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    for proto in ("http", "https", "socks4", "socks5"):
        url = f"https://www.proxy-list.download/api/v1/get?type={proto}"
        try:
            r = _get(session, url, timeout)
            if r.ok and r.text.strip():
                norm = "http" if proto == "https" else proto
                out.extend(_parse_lines(r.text, norm, "proxy-list.download"))
        except requests.RequestException as e:
            logger.debug("proxy-list.download %s failed: %s", proto, e)
    return out


def src_speedx_github(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    base = "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master"
    for proto, fname in (("http", "http.txt"), ("socks4", "socks4.txt"), ("socks5", "socks5.txt")):
        try:
            r = _get(session, f"{base}/{fname}", timeout)
            if r.ok:
                out.extend(_parse_lines(r.text, proto, "speedx"))
        except requests.RequestException as e:
            logger.debug("speedx %s failed: %s", proto, e)
    return out


def src_monosans_github(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    base = "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies"
    for proto in ("http", "socks4", "socks5"):
        try:
            r = _get(session, f"{base}/{proto}.txt", timeout)
            if r.ok:
                out.extend(_parse_lines(r.text, proto, "monosans"))
        except requests.RequestException as e:
            logger.debug("monosans %s failed: %s", proto, e)
    return out


def src_clarketm_github(session: requests.Session, timeout: int) -> list[Proxy]:
    url = "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt"
    try:
        r = _get(session, url, timeout)
        if r.ok:
            return _parse_lines(r.text, "http", "clarketm")
    except requests.RequestException as e:
        logger.debug("clarketm failed: %s", e)
    return []


def src_free_proxy_list(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    pages = (
        ("https://free-proxy-list.net/", "http"),
        ("https://www.sslproxies.org/", "http"),
        ("https://www.us-proxy.org/", "http"),
        ("https://www.socks-proxy.net/", "socks5"),
    )
    for url, proto in pages:
        try:
            r = _get(session, url, timeout)
            if not r.ok:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            table = soup.find("table")
            if not table:
                continue
            for row in table.tbody.find_all("tr") if table.tbody else []:
                cols = [c.get_text(strip=True) for c in row.find_all("td")]
                if len(cols) < 2:
                    continue
                ip, port = cols[0], cols[1]
                if not port.isdigit():
                    continue
                country = cols[3] if len(cols) > 3 else ""
                anon = cols[4] if len(cols) > 4 else ""
                out.append(
                    Proxy(
                        host=ip,
                        port=int(port),
                        protocol=proto,
                        country=country,
                        anonymity=anon,
                        source="free-proxy-list",
                    )
                )
        except (requests.RequestException, AttributeError) as e:
            logger.debug("free-proxy-list %s failed: %s", url, e)
    return out


def src_openproxy_space(session: requests.Session, timeout: int) -> list[Proxy]:
    out: list[Proxy] = []
    proto_map = {"http": "http", "socks4": "socks4", "socks5": "socks5"}
    for proto in proto_map:
        url = f"https://api.openproxy.space/lists/{proto}"
        try:
            r = _get(session, url, timeout)
            if not r.ok:
                continue
            data = r.json()
            entries = data if isinstance(data, list) else data.get("data", [])
            for item in entries[:5]:
                items = item.get("items") or []
                for line in items:
                    p = Proxy.parse(line, protocol=proto, source="openproxy.space")
                    if p:
                        out.append(p)
        except (requests.RequestException, ValueError) as e:
            logger.debug("openproxy.space %s failed: %s", proto, e)
    return out


REGISTRY: dict[str, SourceFn] = {
    "proxyscrape": src_proxyscrape,
    "geonode": src_geonode,
    "proxy_list_download": src_proxy_list_download,
    "speedx_github": src_speedx_github,
    "monosans_github": src_monosans_github,
    "clarketm_github": src_clarketm_github,
    "free_proxy_list": src_free_proxy_list,
    "openproxy_space": src_openproxy_space,
}


class Scraper:
    def __init__(self, cfg: dict):
        sc = cfg.get("scraper", {}) or {}
        self.timeout: int = int(sc.get("timeout", 15))
        self.retries: int = int(sc.get("retries", 2))
        sources_cfg = sc.get("sources", {}) or {}
        self.enabled: list[tuple[str, SourceFn]] = [
            (name, fn) for name, fn in REGISTRY.items() if sources_cfg.get(name, True)
        ]

    def _run_one(self, name: str, fn: SourceFn) -> list[Proxy]:
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with requests.Session() as session:
                    res = fn(session, self.timeout)
                logger.info("source=%s attempt=%d got=%d", name, attempt + 1, len(res))
                return res
            except Exception as e:
                last_exc = e
                logger.debug("source=%s attempt=%d error=%s", name, attempt + 1, e)
        logger.warning("source=%s gave up: %s", name, last_exc)
        return []

    def fetch_all(self) -> list[Proxy]:
        if not self.enabled:
            logger.warning("no scraper sources enabled")
            return []
        merged: dict[str, Proxy] = {}
        with ThreadPoolExecutor(max_workers=min(8, len(self.enabled))) as ex:
            futures = {ex.submit(self._run_one, name, fn): name for name, fn in self.enabled}
            for fut in as_completed(futures):
                name = futures[fut]
                try:
                    items = fut.result()
                except Exception as e:
                    logger.error("source=%s crashed: %s", name, e)
                    continue
                for p in items:
                    merged.setdefault(p.key, p)
        logger.info("scraped total unique=%d from %d sources", len(merged), len(self.enabled))
        return list(merged.values())
