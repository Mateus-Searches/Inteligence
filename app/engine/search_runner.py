"""Orquestrador de uma pesquisa (handler da tarefa `run_search`).

Opera sobre dados de CNPJ já importados: filtra por região/segmento, enriquece
cada estabelecimento com contatos publicados no site e calcula os scores.
A importação do CNPJ é tarefa separada (`import_cnpj`), feita antes.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.commercial_score import CommercialInput
from app.engine.enrichment import enrich_establishment
from app.engine.scoring_service import score_establishment
from app.models import Establishment, Search, Source
from app.models.enums import SearchStatus
from app.sources.website.crawler import Crawler


def _query_establishments(session: Session, params: dict):
    q = select(Establishment)
    ufs = [u.upper() for u in params.get("ufs", [])]
    if ufs:
        q = q.where(Establishment.uf.in_(ufs))
    prefixes = params.get("cnae_prefixes", [])
    if prefixes:
        from sqlalchemy import or_
        q = q.where(or_(*[Establishment.cnae_principal.like(f"{p}%") for p in prefixes]))
    municipios = [m.upper() for m in params.get("municipios", [])]
    if municipios:
        q = q.where(Establishment.municipio_nome.in_(municipios))
    if params.get("only_active", True):
        q = q.where(Establishment.is_active.is_(True))
    return session.scalars(q).all()


def run_search(session: Session, search: Search, *, crawler: Crawler | None = None) -> dict:
    params = dict(search.params or {})
    search.status = SearchStatus.em_andamento
    session.flush()

    crawler = crawler or Crawler()
    source_id = session.scalar(select(Source.id).where(Source.key == "company_site"))
    segment_potential = float(params.get("segment_potential", 0.6))
    today = dt.date.today()

    ests = _query_establishments(session, params)
    enriched = with_contacts = blocked = 0
    for est in ests:
        summary = enrich_establishment(session, est, crawler=crawler, source_id=source_id)
        enriched += 1
        blocked += int(bool(summary.get("blocked")))
        recent = bool(est.data_inicio_atividade and
                      (today - est.data_inicio_atividade).days <= 540)
        ci = CommercialInput(
            site_found=summary.get("site_found"),
            site_up=summary.get("site_found"),
            https=summary.get("https"),
            conversion_channel=summary.get("conversion_channel"),
            recently_opened=recent, segment_potential=segment_potential,
        )
        res = score_establishment(session, est, commercial=ci)
        if est.contacts:
            with_contacts += 1
        _ = res

    stats = {"universo": len(ests), "enriquecidos": enriched,
             "com_contato": with_contacts, "hosts_bloqueados": blocked}
    search.status = SearchStatus.concluida
    search.finished_at = dt.datetime.now(dt.timezone.utc)
    search.stats = stats
    session.flush()
    return stats
