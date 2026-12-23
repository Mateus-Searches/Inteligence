"""Fallback via Google Places (Seção 2/3) — contato oficial p/ leads bloqueados.

Usa a API oficial e licenciada do Google Places APENAS quando autorizada
(paid_sources_enabled + chave). Guarda de orçamento diário via Redis
(INCR+EXPIRE). Não contorna bloqueio algum: é a fonte autorizada alternativa
quando o site da empresa recusa o acesso ou não existe.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.engine.enrichment import _upsert_contact
from app.engine.normalize import normalize_phone_br
from app.models import Company, Domain, Establishment
from app.models.enums import ChannelCategory, ContactKind
from app.sources.places.client import PlacesClient, PlacesDisabled

METHOD = "places_api"

# Tokens genéricos que não ajudam a confirmar que é a mesma empresa.
_STOP = {
    "ltda", "me", "mei", "epp", "eireli", "sa", "s", "a", "cia", "comercio",
    "comercial", "servicos", "servico", "industria", "industrial", "e", "de",
    "da", "do", "dos", "das", "em", "para", "ltda.", "representacoes",
    "empreendimentos", "participacoes", "distribuidora", "grupo", "go",
}


def _norm_tokens(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9 ]", " ", t).lower()
    return {w for w in t.split() if len(w) >= 4 and w not in _STOP}


def _name_matches(empresa: str, display: str) -> bool:
    """True se o nome do Google confere com o da empresa (evita casar errado)."""
    a, b = _norm_tokens(empresa), _norm_tokens(display)
    if not a or not b:
        return False
    return len(a & b) >= 1


def _redis():
    import redis
    return redis.from_url(get_settings().redis_url)


def _usage_key() -> str:
    return "places:usage:" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")


def usage_today() -> int:
    try:
        v = _redis().get(_usage_key())
        return int(v) if v else 0
    except Exception:
        return 0


def budget_remaining() -> int:
    s = get_settings()
    return max(0, int(s.google_places_daily_budget) - usage_today())


def _consume_budget() -> int:
    """Incrementa o contador do dia (expira em 48h) e devolve o novo total."""
    r = _redis()
    k = _usage_key()
    n = int(r.incr(k))
    if n == 1:
        r.expire(k, 60 * 60 * 48)
    return n


def _query_for(session: Session, est: Establishment) -> tuple[str, str] | None:
    """Devolve (nome_da_empresa, query_textual) ou None."""
    nome = est.nome_fantasia
    if not nome:
        nome = session.scalar(select(Company.razao_social).where(Company.id == est.company_id))
    if not nome:
        return None
    nome = nome.strip()
    partes = [nome]
    if est.municipio_nome:
        partes.append(est.municipio_nome.strip())
    if est.uf:
        partes.append(est.uf.strip())
    return nome, ", ".join(partes)


def places_fallback_for(session: Session, est: Establishment, *,
                        source_id: int | None,
                        client: PlacesClient | None = None) -> dict:
    """Busca contato oficial no Places e grava Domain/telefone (idempotente).

    Retornos possíveis: {'skipped':...}, {'budget_exceeded':True},
    {'found':bool, 'site':bool, 'phone':bool}, {'error':...}.
    """
    client = client or PlacesClient()
    if not client.enabled():
        return {"skipped": "places_inerte"}
    if budget_remaining() <= 0:
        return {"budget_exceeded": True}
    qf = _query_for(session, est)
    if not qf:
        return {"skipped": "sem_nome"}
    nome, query = qf

    # Conta a chamada ANTES de executá-la (conservador: falha também consome cota).
    _consume_budget()
    try:
        resp = client.text_search(query, max_results=1)
    except PlacesDisabled:
        return {"skipped": "places_inerte"}
    except Exception as exc:  # erro de rede/HTTP — não derruba a fila
        return {"error": str(exc)[:200]}

    places = resp.get("places") or []
    if not places:
        return {"found": False, "query": query}

    storable, _ = PlacesClient.split_result(places[0])
    display = (storable.get("displayName") or {})
    display_text = display.get("text") if isinstance(display, dict) else str(display)

    # TRAVA DE PRECISÃO: só grava se o nome do Google confere com o da empresa.
    if not _name_matches(nome, display_text or ""):
        return {"found": True, "low_match": True, "google": display_text, "query": query}

    now = dt.datetime.now(dt.timezone.utc)
    site_uri = storable.get("websiteUri")
    phone_raw = (storable.get("nationalPhoneNumber")
                 or storable.get("internationalPhoneNumber"))
    evidence = site_uri or f"places:{storable.get('id', '')}"
    got_site = got_phone = False

    if site_uri:
        host = (urlparse(site_uri).netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            dom = session.scalar(select(Domain).where(
                Domain.establishment_id == est.id, Domain.domain == host))
            if not dom:
                session.add(Domain(establishment_id=est.id, domain=host,
                                   is_canonical=False, last_checked_at=now))
            got_site = True

    if phone_raw:
        np = normalize_phone_br(phone_raw, default_ddd=None)
        if np and np.get("valid") and np.get("e164"):
            # Telefone público do Google = linha de atendimento (não é o dono).
            _upsert_contact(
                session, est.id, kind=ContactKind.telefone,
                value_normalized=np["e164"], value_raw=phone_raw,
                channel_category=ChannelCategory.D, department_hint="atendimento",
                source_id=source_id, evidence_url=evidence, method=METHOD,
                collected_at=now, line_type=np.get("line_type"),
                confidence_points=0.4,
            )
            got_phone = True

    return {"found": True, "site": got_site, "phone": got_phone, "query": query}
