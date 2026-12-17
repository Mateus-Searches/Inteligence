"""Conformidade com robots.txt (Seção 4 — respeito a robots.txt e termos)."""
from __future__ import annotations

from urllib.robotparser import RobotFileParser


def can_fetch(robots_txt: str, user_agent: str, url: str) -> bool:
    """Decide se `url` pode ser coletada, a partir do conteúdo de robots.txt.

    Fail-closed on parse impossível só quando houver Disallow explícito; na
    ausência de robots.txt o padrão da web é permitir.
    """
    if not robots_txt.strip():
        return True
    rp = RobotFileParser()
    rp.parse(robots_txt.splitlines())
    return rp.can_fetch(user_agent, url)


def crawl_delay(robots_txt: str, user_agent: str) -> float | None:
    if not robots_txt.strip():
        return None
    rp = RobotFileParser()
    rp.parse(robots_txt.splitlines())
    try:
        d = rp.crawl_delay(user_agent)
        return float(d) if d is not None else None
    except Exception:
        return None
