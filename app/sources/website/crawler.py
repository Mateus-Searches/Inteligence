"""Crawler de sites empresariais em níveis (Seção 4), seguro e educado.

- Passa pelo guard anti-SSRF antes de cada requisição; revalida cada redirect.
- Respeita robots.txt e crawl-delay; limite de bytes por resposta; timeout.
- Limite de concorrência por domínio (delay), circuit breaker por host.
- Testável offline: injete `fetcher(url) -> (status, final_url, text)`.

Este módulo NÃO contorna CAPTCHA/bloqueio. Diante de 401/403/429/CAPTCHA,
registra a limitação e desiste do host (o chamador usa outra fonte).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from app.config import get_settings
from app.security.ssrf import UnsafeUrlError, assert_safe_url
from app.sources.website.extractor import RELEVANT_PATH_HINTS, extract_contacts
from app.sources.website.robots import can_fetch, crawl_delay

BLOCK_STATUSES = {401, 403, 407, 429}

# Frases INEQUÍVOCAS de muro de verificação anti-robô (status 200, mas é um
# "challenge wall"). Detectar e RECUAR — nunca contornar (Seção 4).
# IMPORTANTE: NÃO tratamos a mera presença de reCAPTCHA/hCaptcha (comum em
# formulários de contato legítimos) nem do beacon do Cloudflare (/cdn-cgi/
# challenge-platform, injetado em sites normais) como bloqueio — isso gerava
# falso positivo e descartava bons contatos. Só frases de muro real contam.
CHALLENGE_PHRASES = (
    "just a moment...",
    "checking your browser before accessing",
    "enable javascript and cookies to continue",
    "attention required! | cloudflare",
    "ddos protection by cloudflare",
    "verifying you are human",
    "verify you are human",
    "please verify you are a human",
    "one more step before you continue",
    "confirme que você é humano",
    "aguarde enquanto verificamos",
    "estamos verificando a segurança da sua conexão",
    "verificando se o site",
    "você precisa habilitar o javascript e os cookies",
)


def looks_like_challenge(html: str) -> bool:
    """True só quando a página é claramente um muro de verificação anti-robô."""
    low = html[:30000].lower()
    return any(p in low for p in CHALLENGE_PHRASES)


@dataclass
class CrawlResult:
    domain: str
    pages_fetched: int = 0
    contacts: dict = field(default_factory=dict)  # agregado do extractor
    https: bool | None = None
    site_up: bool | None = None
    blocked: bool = False
    notes: list[str] = field(default_factory=list)


class Crawler:
    def __init__(self, fetcher=None, *, max_failures_per_host: int = 3):
        self.settings = get_settings()
        self._fetcher = fetcher or self._http_fetch
        self._robots_cache: dict[str, str] = {}
        self._last_request: dict[str, float] = {}
        self._failures: dict[str, int] = {}
        self.max_failures = max_failures_per_host

    # ---- rede real (não usada nos testes offline) ----
    def _http_fetch(self, url: str):
        import httpx

        assert_safe_url(url)  # bloqueia alvo não-público; revalida abaixo nos redirects
        with httpx.Client(
            timeout=self.settings.crawler_request_timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": self.settings.crawler_user_agent},
        ) as client:
            current = url
            for _ in range(4):
                r = client.get(current)
                if r.is_redirect:
                    current = urljoin(current, r.headers.get("location", ""))
                    assert_safe_url(current)  # revalida cada salto (anti-rebind)
                    continue
                body = r.content[: self.settings.crawler_max_bytes_per_response]
                return r.status_code, str(r.url), body.decode(r.encoding or "utf-8", "replace")
            return 310, current, ""  # loop de redirect

    # ---- controle de ritmo e robots ----
    def _respect_delay(self, host: str, robots_txt: str):
        delay = (crawl_delay(robots_txt, self.settings.crawler_user_agent)
                 or self.settings.crawler_per_domain_delay_seconds)
        last = self._last_request.get(host)
        if last is not None:
            wait = delay - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def _get_robots(self, scheme: str, host: str) -> str:
        if host not in self._robots_cache:
            try:
                status, _, text = self._fetcher(f"{scheme}://{host}/robots.txt")
                self._robots_cache[host] = text if status == 200 else ""
            except Exception:
                self._robots_cache[host] = ""
        return self._robots_cache[host]

    def _fetch_allowed(self, url: str):
        host = urlparse(url).hostname or ""
        scheme = urlparse(url).scheme or "https"
        if self._failures.get(host, 0) >= self.max_failures:
            return None, "circuit_open"
        robots = self._get_robots(scheme, host)
        if self.settings.crawler_respect_robots and not can_fetch(
            robots, self.settings.crawler_user_agent, url
        ):
            return None, "robots_disallow"
        self._respect_delay(host, robots)
        try:
            status, final_url, text = self._fetcher(url)
        except UnsafeUrlError as e:
            return None, f"ssrf:{e}"
        except Exception as e:  # rede, TLS, etc.
            self._failures[host] = self._failures.get(host, 0) + 1
            return None, f"erro:{type(e).__name__}"
        if status in BLOCK_STATUSES:
            self._failures[host] = self.max_failures  # desiste do host
            return None, f"bloqueado:{status}"
        if status >= 400:
            self._failures[host] = self._failures.get(host, 0) + 1
            return None, f"http:{status}"
        if looks_like_challenge(text):
            # Muro de CAPTCHA/desafio: desiste do host e registra (não contorna).
            self._failures[host] = self.max_failures
            return None, "bloqueado:captcha"
        return (final_url, text), None

    def crawl(self, domain: str) -> CrawlResult:
        domain = domain.strip().lower().lstrip("www.")
        res = CrawlResult(domain=domain)
        home_url = f"https://{domain}/"
        out = self._fetch_allowed(home_url)
        if out[0] is None:
            # tenta http se https falhar por erro de conexão
            res.notes.append(f"home https: {out[1]}")
            if out[1].startswith(("erro", "http:")):
                out = self._fetch_allowed(f"http://{domain}/")
                res.https = False if out[0] else None
            if out[0] is None:
                res.blocked = out[1].startswith("bloqueado")
                res.site_up = False if "erro" in out[1] or "http:" in out[1] else None
                res.notes.append(f"home: {out[1]}")
                return res
        else:
            res.https = True

        final_url, html = out[0]
        res.site_up = True
        res.pages_fetched += 1
        agg = self._merge(res, extract_contacts(html))

        # Nível 2: segue links institucionais relevantes
        for link in self._relevant_links(html, final_url)[: self.settings.crawler_max_pages_per_company - 1]:
            got = self._fetch_allowed(link)
            if got[0] is None:
                res.notes.append(f"{link}: {got[1]}")
                continue
            res.pages_fetched += 1
            self._merge(res, extract_contacts(got[0][1]))
        res.contacts = agg
        return res

    # ---- helpers ----
    def _relevant_links(self, html: str, base_url: str) -> list[str]:
        from selectolax.lexbor import LexborHTMLParser
        base_host = urlparse(base_url).hostname or ""
        found: list[str] = []
        seen = set()
        for a in LexborHTMLParser(html).css("a[href]"):
            href = a.attributes.get("href") or ""
            full = urljoin(base_url, href)
            if urlparse(full).hostname != base_host:
                continue
            path = urlparse(full).path.lower()
            if any(h in path for h in RELEVANT_PATH_HINTS) and full not in seen:
                seen.add(full)
                found.append(full)
        return found

    def _merge(self, res: CrawlResult, data: dict) -> dict:
        agg = res.contacts
        agg.setdefault("emails", {})
        agg.setdefault("phones", {})
        agg["org_name"] = agg.get("org_name") or data.get("org_name")
        agg["has_whatsapp_hint"] = agg.get("has_whatsapp_hint", False) or data["has_whatsapp_hint"]
        for e in data["emails"]:
            agg["emails"][e["value"]] = e
        for p in data["phones"]:
            agg["phones"][p["e164"]] = p
        return agg
