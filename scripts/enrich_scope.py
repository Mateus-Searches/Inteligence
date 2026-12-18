"""Enriquece um recorte (município + capital mínimo): crawl de sites publicados +
score, com commit por estabelecimento (o progresso persiste) e crawler
compartilhado (cache de robots e rate-limit por domínio).

Uso (no container api):
  python -m scripts.enrich_scope --municipio "RIO VERDE" --min-capital 100000
"""
from __future__ import annotations

import argparse
import datetime as dt

from sqlalchemy import select

from app.db import session_scope
from app.engine.commercial_score import CommercialInput
from app.engine.enrichment import enrich_establishment
from app.engine.scoring_service import score_establishment
from app.models import Company, Establishment, Source
from app.sources.registry import seed_sources
from app.sources.website.crawler import Crawler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--municipio", required=True)
    ap.add_argument("--min-capital", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    with session_scope() as s:
        seed_sources(s)
        q = (select(Establishment.id)
             .join(Company, Company.id == Establishment.company_id)
             .where(Establishment.municipio_nome == a.municipio.upper(),
                    Establishment.is_active.is_(True),
                    Company.capital_social >= a.min_capital)
             .order_by(Company.capital_social.desc()))
        if a.limit:
            q = q.limit(a.limit)
        ids = list(s.scalars(q))
    print(f"alvo: {len(ids)} estabelecimentos", flush=True)

    crawler = Crawler()
    today = dt.date.today()
    done = with_contact = 0
    for eid in ids:
        try:
            with session_scope() as s:
                src_id = s.scalar(select(Source.id).where(Source.key == "company_site"))
                est = s.get(Establishment, eid)
                summ = enrich_establishment(s, est, crawler=crawler, source_id=src_id)
                recent = bool(est.data_inicio_atividade
                              and (today - est.data_inicio_atividade).days <= 540)
                ci = CommercialInput(
                    site_found=summ.get("site_found"), site_up=summ.get("site_found"),
                    https=summ.get("https"), conversion_channel=summ.get("conversion_channel"),
                    recently_opened=recent, segment_potential=0.6)
                score_establishment(s, est, commercial=ci)
                if est.contacts:
                    with_contact += 1
        except Exception as e:  # uma falha num site não derruba o lote
            print(f"  [erro eid={eid}] {type(e).__name__}: {e}", flush=True)
        done += 1
        if done % 25 == 0:
            print(f"  {done}/{len(ids)} processados, {with_contact} com contato", flush=True)

    print(f"CONCLUIDO: {done} processados, {with_contact} com contato publicado", flush=True)


if __name__ == "__main__":
    main()
