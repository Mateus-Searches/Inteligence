"""Proteção do coletor contra SSRF, DNS rebinding e acesso a redes internas (Seção 19).

Resolve o host e bloqueia endereços privados, de loopback, link-local,
reservados e o IP de metadados de nuvem (169.254.169.254). Todo acesso do
crawler deve passar por `assert_safe_url` antes da requisição.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.config import get_settings

_BLOCKED_HOSTS = {"metadata.google.internal", "metadata"}


class UnsafeUrlError(Exception):
    pass


def _ip_is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if (addr.is_private or addr.is_loopback or addr.is_link_local
            or addr.is_multicast or addr.is_reserved or addr.is_unspecified):
        return False
    # IMDS de nuvem
    if str(addr) in {"169.254.169.254", "fd00:ec2::254"}:
        return False
    return True


def resolve_all(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return sorted({i[4][0] for i in infos})


def assert_safe_url(url: str) -> list[str]:
    """Levanta UnsafeUrlError se o destino não for seguro. Retorna os IPs resolvidos.

    O chamador DEVE conectar a um desses IPs (pin), não resolver de novo, para
    evitar DNS rebinding entre a checagem e a conexão.
    """
    settings = get_settings()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError(f"esquema não permitido: {parsed.scheme}")
    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("URL sem host")
    if host.lower() in _BLOCKED_HOSTS:
        raise UnsafeUrlError(f"host bloqueado: {host}")

    try:
        ips = resolve_all(host)
    except socket.gaierror as e:
        raise UnsafeUrlError(f"falha de DNS: {e}") from e

    if not settings.allow_private_networks:
        for ip in ips:
            if not _ip_is_public(ip):
                raise UnsafeUrlError(f"host resolve para endereço não público: {ip}")
    return ips
