"""Client metadata for audit and sessions.

``request.client.host`` is used as-is. When AAP runs behind a reverse proxy, run
uvicorn with ``--proxy-headers --forwarded-allow-ips=<proxy ip>`` so the real
client IP is resolved from trusted proxies only (never trust X-Forwarded-For blindly).
"""

import ipaddress
from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class ClientInfo:
    ip: str | None
    user_agent: str | None


def get_client_info(request: Request) -> ClientInfo:
    host = request.client.host if request.client else None
    try:
        ip = str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        ip = None
    ua = request.headers.get("user-agent")
    return ClientInfo(ip=ip, user_agent=ua[:512] if ua else None)
