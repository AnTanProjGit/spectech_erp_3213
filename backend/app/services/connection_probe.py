import asyncio
import ipaddress
import socket
from collections.abc import Sequence

import httpx


class ProbeTargetNotAllowed(ValueError):
    pass


def parse_probe_url(raw_url: str) -> httpx.URL:
    try:
        url = httpx.URL(raw_url.strip())
    except (ValueError, httpx.InvalidURL) as exc:
        raise ProbeTargetNotAllowed from exc
    if url.scheme not in {"http", "https"} or not url.host or url.userinfo or url.fragment:
        raise ProbeTargetNotAllowed
    return url


def probe_address_allowed(address: str, allow_local: bool) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return allow_local
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return False
    return ip.is_global or (allow_local and ip.is_private)


async def probe_http_status(
    raw_url: str, allowed_urls: Sequence[str], *, allow_local: bool,
) -> int | None:
    url = parse_probe_url(raw_url)
    if not any(url == parse_probe_url(allowed) for allowed in allowed_urls):
        raise ProbeTargetNotAllowed

    try:
        async with asyncio.timeout(3):
            addresses = await asyncio.get_running_loop().getaddrinfo(
                url.raw_host.decode("ascii"), None, type=socket.SOCK_STREAM,
            )
            resolved = list(dict.fromkeys(row[4][0] for row in addresses))
            if not resolved or not all(probe_address_allowed(address, allow_local) for address in resolved):
                raise ProbeTargetNotAllowed

            async with httpx.AsyncClient(timeout=2.5, follow_redirects=False, trust_env=False) as client:
                for address in resolved:
                    try:
                        # Connect to the checked IP while retaining the HTTP host and TLS identity.
                        response = await client.request(
                            "HEAD", url.copy_with(host=address),
                            headers={"Host": url.netloc.decode("ascii")},
                            extensions={"sni_hostname": url.raw_host.decode("ascii")},
                        )
                        return response.status_code
                    except httpx.ConnectError:
                        continue
    except (OSError, TimeoutError, httpx.RequestError):
        return None
    return None
