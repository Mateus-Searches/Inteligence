"""Registro de fontes e semeadura da tabela `sources`.

As políticas abaixo são conservadoras e devem ser revisadas juridicamente por
fonte antes de ativar coleta em produção (Seção 19). APIs pagas nascem
desabilitadas e exigem autorização administrativa.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from app.models import Source
from app.sources.base import SourceDescriptor

DESCRIPTORS: list[SourceDescriptor] = [
    SourceDescriptor(
        key="cnpj_rf", name="Receita Federal — Dados Abertos CNPJ", kind="oficial",
        priority=10, reliability=0.95, storage_policy="dados abertos públicos",
        reuse_policy="uso permitido; citar origem",
        legal_basis="dados públicos oficiais", notes="Espinha dorsal da identificação.",
    ),
    SourceDescriptor(
        key="company_site", name="Site oficial da empresa", kind="site",
        priority=20, reliability=0.8, rate_limit_per_min=30,
        storage_policy="apenas dados comerciais publicados",
        reuse_policy="respeitar robots.txt e termos do site",
        legal_basis="interesse legítimo (contato comercial publicado)",
    ),
    SourceDescriptor(
        key="registro_br", name="Registro.br / DNS / RDAP", kind="dominio",
        priority=30, reliability=0.7,
        reuse_policy="RDAP só dentro das condições do provedor; sem prospecção sobre titular",
        legal_basis="validação técnica de domínio",
    ),
    SourceDescriptor(
        key="google_places", name="Google Places API (New)", kind="api_licenciada",
        priority=35, reliability=0.85, cost_per_lookup=0.017,
        requires_authorization=True, enabled=False,
        storage_policy="separar campos armazenáveis dos apenas exibíveis (termos Google)",
        reuse_policy="conforme Google Maps Platform ToS; não tornar dependência obrigatória",
        legal_basis="API oficial licenciada", notes="Inerte até chave + autorização.",
    ),
    SourceDescriptor(
        key="search_api", name="API de busca autorizada (Bing/Brave/etc.)", kind="busca",
        priority=40, reliability=0.6, requires_authorization=True, enabled=False,
        reuse_policy="conforme contrato do provedor",
    ),
    SourceDescriptor(
        key="econodata", name="Econodata (API licenciada)", kind="api_licenciada",
        priority=50, reliability=0.85, cost_per_lookup=0.10,
        requires_authorization=True, enabled=False,
        reuse_policy="conforme contrato; validar direitos de armazenamento/exportação",
    ),
    SourceDescriptor(
        key="speedio", name="Speedio (API licenciada)", kind="api_licenciada",
        priority=50, reliability=0.85, cost_per_lookup=0.10,
        requires_authorization=True, enabled=False,
    ),
]


def seed_sources(session: Session) -> int:
    """Insere/atualiza as fontes. Idempotente."""
    now = dt.datetime.now(dt.timezone.utc)
    count = 0
    existing = {s.key: s for s in session.query(Source).all()}
    for d in DESCRIPTORS:
        row = existing.get(d.key)
        if row is None:
            row = Source(key=d.key)
            session.add(row)
            count += 1
        row.name = d.name
        row.kind = d.kind
        row.priority = d.priority
        row.cost_per_lookup = d.cost_per_lookup
        row.reliability = d.reliability
        row.rate_limit_per_min = d.rate_limit_per_min
        row.storage_policy = d.storage_policy
        row.reuse_policy = d.reuse_policy
        row.enabled = d.enabled and not d.requires_authorization
        row.notes = (d.notes + (" | requer autorização" if d.requires_authorization else "")).strip(" |")
        row.updated_at = now
    session.flush()
    return count
