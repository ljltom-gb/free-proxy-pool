from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Proxy:
    host: str
    port: int
    protocol: str = "http"
    country: str = ""
    anonymity: str = ""
    latency_ms: int = -1
    alive: bool = False
    source: str = ""
    last_checked: float = 0.0
    username: Optional[str] = None
    password: Optional[str] = None

    @property
    def key(self) -> str:
        return f"{self.protocol}://{self.host}:{self.port}"

    @property
    def addr(self) -> str:
        return f"{self.host}:{self.port}"

    def to_url(self) -> str:
        if self.username and self.password:
            return f"{self.protocol}://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"{self.protocol}://{self.host}:{self.port}"

    def to_requests_proxies(self) -> dict:
        url = self.to_url()
        if self.protocol in ("socks4", "socks5"):
            return {"http": url, "https": url}
        return {"http": url, "https": url}

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d

    @classmethod
    def parse(cls, raw: str, protocol: str = "http", source: str = "") -> Optional["Proxy"]:
        raw = raw.strip()
        if not raw:
            return None
        if "://" in raw:
            scheme, _, rest = raw.partition("://")
            protocol = scheme.lower()
            raw = rest
        userpass = None
        if "@" in raw:
            userpass, _, raw = raw.partition("@")
        if ":" not in raw:
            return None
        host, _, port_s = raw.partition(":")
        port_s = port_s.split("/")[0].split("?")[0].strip()
        if not port_s.isdigit():
            return None
        port = int(port_s)
        if not (0 < port < 65536):
            return None
        host = host.strip()
        if not host or " " in host:
            return None
        username = password = None
        if userpass and ":" in userpass:
            username, _, password = userpass.partition(":")
        return cls(
            host=host,
            port=port,
            protocol=protocol.lower(),
            source=source,
            username=username,
            password=password,
        )
