"""Estatísticas dos dados para o painel.

Resume o que o sistema tem, o que foi importado da Receita (copiado), a
qualidade/enriquecimento e a distribuição geográfica e por segmento. Tudo
calculado via SQL agregado (rápido mesmo com centenas de milhares de linhas).
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

# Cache do painel: as agregações pesadas (contagens sobre milhões de linhas) são
# pré-calculadas e servidas instantaneamente. Atualizado por scripts.refresh_stats
# (agendado) ou sob demanda.
CACHE_PATH = Path(os.getenv("STATS_CACHE_PATH", "data/stats_cache.json"))


def read_cache() -> dict | None:
    try:
        if CACHE_PATH.exists():
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def refresh_cache(session: Session) -> dict:
    payload = build_stats(session)
    payload["atualizado_em"] = dt.datetime.now(dt.timezone.utc).isoformat()
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE_PATH)
    except Exception:
        pass
    return payload

from app.models import (
    Cnae,
    Company,
    Contact,
    Domain,
    Establishment,
    Export,
    Partner,
    Score,
    Source,
)
from app.models.enums import ContactKind


def _val(x):
    """Converte Enum em string serializável."""
    return getattr(x, "value", x)


def _count(session: Session, model, *where) -> int:
    stmt = select(func.count()).select_from(model)
    for w in where:
        stmt = stmt.where(w)
    return int(session.scalar(stmt) or 0)


def build_stats(session: Session) -> dict:
    # --- Totais no sistema ---
    empresas = _count(session, Company)
    estab = _count(session, Establishment)
    estab_ativos = _count(session, Establishment, Establishment.is_active.is_(True))
    socios = _count(session, Partner)
    contatos = _count(session, Contact)
    dominios = _count(session, Domain)
    scores_atuais = _count(session, Score, Score.is_current.is_(True))

    # --- Enriquecimento ---
    estab_com_contato = int(
        session.scalar(select(func.count(func.distinct(Contact.establishment_id)))) or 0
    )
    canais = [
        {"canal": _val(c), "total": int(n)}
        for c, n in session.execute(
            select(Contact.channel_category, func.count())
            .group_by(Contact.channel_category)
            .order_by(func.count().desc())
        ).all()
    ]
    dominios_no_ar = _count(session, Domain, Domain.website_up.is_(True))
    com_whatsapp = int(
        session.scalar(
            select(func.count(func.distinct(Contact.establishment_id)))
            .where(Contact.kind == ContactKind.whatsapp)
        ) or 0
    )
    com_email_enriquecido = int(
        session.scalar(
            select(func.count(func.distinct(Contact.establishment_id)))
            .where(Contact.kind == ContactKind.email)
        ) or 0
    )
    com_site = int(
        session.scalar(select(func.count(func.distinct(Domain.establishment_id)))) or 0
    )
    alta_confianca = _count(
        session, Score, Score.is_current.is_(True), Score.confidence >= 80
    )
    alto_potencial = _count(
        session, Score, Score.is_current.is_(True), Score.commercial >= 70
    )

    # --- Qualidade (contatos originais da Receita e faixas de confiança) ---
    rf_telefone = _count(
        session, Establishment, Establishment.rf_telefone1.is_not(None)
    )
    rf_email = _count(session, Establishment, Establishment.rf_email.is_not(None))
    faixas = [
        {"faixa": _val(b), "total": int(n)}
        for b, n in session.execute(
            select(Score.confidence_band, func.count())
            .where(Score.is_current.is_(True))
            .group_by(Score.confidence_band)
            .order_by(func.count().desc())
        ).all()
    ]

    # --- Situação cadastral (o que foi copiado, por status) ---
    situacoes = [
        {"situacao": _val(s), "total": int(n)}
        for s, n in session.execute(
            select(Establishment.situacao, func.count())
            .group_by(Establishment.situacao)
            .order_by(func.count().desc())
        ).all()
    ]

    # --- Geografia ---
    por_uf = [
        {"uf": uf or "—", "total": int(n)}
        for uf, n in session.execute(
            select(Establishment.uf, func.count())
            .group_by(Establishment.uf)
            .order_by(func.count().desc())
        ).all()
    ]
    top_municipios = [
        {"municipio": m or "—", "total": int(n)}
        for m, n in session.execute(
            select(Establishment.municipio_nome, func.count())
            .where(Establishment.is_active.is_(True))
            .group_by(Establishment.municipio_nome)
            .order_by(func.count().desc())
            .limit(12)
        ).all()
    ]

    # --- Segmentos (CNAE principal) ---
    top_cnae = []
    for code, n in session.execute(
        select(Establishment.cnae_principal, func.count())
        .where(Establishment.is_active.is_(True))
        .group_by(Establishment.cnae_principal)
        .order_by(func.count().desc())
        .limit(12)
    ).all():
        descr = session.get(Cnae, code).description if code else None
        top_cnae.append(
            {"cnae": code or "—", "descricao": descr or "", "total": int(n)}
        )

    # --- Importações (Receita Federal): janela e fontes ---
    primeira = session.scalar(select(func.min(Establishment.created_at)))
    ultima = session.scalar(select(func.max(Establishment.updated_at)))
    fontes = [
        {
            "nome": s.name,
            "tipo": s.kind,
            "confiabilidade": s.reliability,
            "ativa": s.enabled,
            "ultimo_ok": s.last_ok_at.isoformat() if s.last_ok_at else None,
        }
        for s in session.scalars(select(Source).order_by(Source.priority)).all()
    ]
    ufs_distintas = int(
        session.scalar(
            select(func.count(func.distinct(Establishment.uf)))
        )
        or 0
    )

    # --- Exportações registradas ---
    exports_registrados = _count(session, Export)

    # --- Tamanho do banco (best effort; só PostgreSQL) ---
    db_tamanho = None
    try:
        db_tamanho = session.scalar(
            text("SELECT pg_size_pretty(pg_database_size(current_database()))")
        )
    except Exception:
        db_tamanho = None

    pct_com_contato = round(100 * estab_com_contato / estab_ativos, 1) if estab_ativos else 0.0

    return {
        "totais": {
            "empresas": empresas,
            "estabelecimentos": estab,
            "estabelecimentos_ativos": estab_ativos,
            "socios": socios,
            "contatos": contatos,
            "dominios": dominios,
            "scores_atuais": scores_atuais,
        },
        "enriquecimento": {
            "estab_com_contato": estab_com_contato,
            "pct_com_contato": pct_com_contato,
            "canais": canais,
            "dominios_no_ar": dominios_no_ar,
            "com_whatsapp": com_whatsapp,
            "com_email": com_email_enriquecido,
            "com_site": com_site,
            "alta_confianca": alta_confianca,
            "alto_potencial": alto_potencial,
        },
        "qualidade": {
            "rf_telefone": rf_telefone,
            "rf_email": rf_email,
            "faixas_confianca": faixas,
            "situacoes": situacoes,
        },
        "geografia": {"por_uf": por_uf, "top_municipios": top_municipios},
        "segmentos": {"top_cnae": top_cnae},
        "importacoes": {
            "primeira_carga": primeira.isoformat() if primeira else None,
            "ultima_atualizacao": ultima.isoformat() if ultima else None,
            "ufs_distintas": ufs_distintas,
            "fontes": fontes,
        },
        "exportacoes": {"registros": exports_registrados},
        "sistema": {"banco_tamanho": db_tamanho},
    }
