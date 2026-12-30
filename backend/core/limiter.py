# limiter.py — single shared slowapi Limiter instance with proxy-aware IP extraction.

import ipaddress

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from core.config import settings


def _parse_trusted_proxies(raw: str) -> list[ipaddress._BaseNetwork]:
    networks: list[ipaddress._BaseNetwork] = []
    for item in (raw or "").split(","):
        token = item.strip()
        if not token:
            continue
        try:
            networks.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted_proxy(peer_ip: str, trusted_nets: list[ipaddress._BaseNetwork]) -> bool:
    if not peer_ip or not trusted_nets:
        return False
    try:
        addr = ipaddress.ip_address(peer_ip)
    except ValueError:
        return False
    return any(addr in net for net in trusted_nets)


def get_client_ip(request: Request) -> str:
    """
    Resolve caller IP for rate limiting.
    Only trusts X-Forwarded-For / X-Real-IP when the direct peer IP is in TRUSTED_PROXY_CIDRS.
    """
    peer_ip = get_remote_address(request)
    trusted_nets = _parse_trusted_proxies(settings.trusted_proxy_cidrs)
    if _is_trusted_proxy(peer_ip, trusted_nets):
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            # Walk right-to-left (closest proxy first) and pick the first untrusted client IP.
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            for candidate in reversed(parts):
                try:
                    ipaddress.ip_address(candidate)
                except ValueError:
                    continue
                if not _is_trusted_proxy(candidate, trusted_nets):
                    return candidate
            if parts:
                return parts[0]
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            try:
                ipaddress.ip_address(real_ip)
                return real_ip
            except ValueError:
                pass
    return peer_ip


limiter = Limiter(key_func=get_client_ip)
