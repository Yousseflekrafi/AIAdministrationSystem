"""Outbound network guard for customer database hosts (SSRF protection).

A customer-supplied host must never make AAP's backend talk to cloud metadata
endpoints, link-local services or, in production, AAP's own loopback interface.
Private networks stay allowed: customer databases commonly live on them.

Limitation: DNS can change between this check and the actual connection (DNS
rebinding). The check runs on every connection test and engine creation, and the
customer database role should still be least-privilege.
"""

import asyncio
import ipaddress
import socket

from app.core.config import get_settings
from app.core.exceptions import AppError

_ALWAYS_BLOCKED = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # link-local, incl. cloud metadata 169.254.169.254
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba Cloud metadata
    ipaddress.ip_network("224.0.0.0/4"),  # multicast
    ipaddress.ip_network("240.0.0.0/4"),  # reserved
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
    ipaddress.ip_network("fd00:ec2::254/128"),  # AWS IPv6 metadata
]


class HostNotAllowedError(AppError):
    code = "HOST_NOT_ALLOWED"
    message = "This database host is not allowed."


def check_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if any(ip in network for network in _ALWAYS_BLOCKED):
        raise HostNotAllowedError()
    if ip.is_loopback and not get_settings().loopback_connections_allowed:
        raise HostNotAllowedError("Loopback addresses are not allowed as database hosts.")


async def validate_host(host: str, port: int) -> None:
    """Resolve the host and reject it if any resolved address is blocked."""
    try:
        check_ip(ipaddress.ip_address(host))
        return
    except ValueError:
        pass
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.getaddrinfo(host, port, type=socket.SOCK_STREAM), timeout=5
        )
    except (OSError, TimeoutError) as exc:
        raise AppError(
            "The database host could not be resolved.", code="HOST_UNRESOLVABLE"
        ) from exc
    for info in infos:
        check_ip(ipaddress.ip_address(info[4][0]))
