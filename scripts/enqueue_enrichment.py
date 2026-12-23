"""Enfileira tarefas de enriquecimento para os workers (Seção 12).

Seleciona estabelecimentos ativos (por UF/município/CNAE/capital), dos mais
qualificáveis para os menos (capital desc), PULANDO os que já têm score atual e
os que já estão na fila. Idempotente — pode rodar várias vezes para repor a fila.

Uso (no container api):
  python -m scripts.enqueue_enrichment --uf GO --min-capital 50000 --limit 20000
  python -m scripts.enqueue_enrichment --municipio "GOIANIA" --only-rf-contato
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from app.db import session_scope
from app.models import Company, Establishment, Score, Task
from app.models.enums import TaskStatus


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf")
    ap.add_argument("--municipio")
    ap.add_argument("--cnae", help="prefixo de CNAE")
    ap.add_argument("--min-capital", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=20000)
    ap.add_argument("--only-rf-contato", action="store_true",
                    help="só estabelecimentos com e-mail/telefone da Receita (mais crawláveis)")
    a = ap.parse_args()

    with session_scope() as s:
        # Estabelecimentos já na fila (pendente/em_andamento) — para não duplicar.
        enfileirados: set[int] = set()
        for t in s.scalars(select(Task).where(
                Task.kind == "enrich_establishment",
                Task.status.in_([TaskStatus.pendente, TaskStatus.em_andamento]))):
            try:
                enfileirados.add(int((t.payload or {}).get("establishment_id")))
            except (TypeError, ValueError):
                pass

        q = (select(Establishment.id, Company.capital_social)
             .join(Company, Company.id == Establishment.company_id)
             .where(Establishment.is_active.is_(True),
                    Company.capital_social >= a.min_capital,
                    ~select(Score.id).where(
                        Score.establishment_id == Establishment.id,
                        Score.is_current.is_(True)).exists()))
        if a.uf:
            q = q.where(Establishment.uf == a.uf.upper())
        if a.municipio:
            q = q.where(Establishment.municipio_nome == a.municipio.upper())
        if a.cnae:
            q = q.where(Establishment.cnae_principal.like(f"{a.cnae}%"))
        if a.only_rf_contato:
            q = q.where((Establishment.rf_email.is_not(None))
                        | (Establishment.rf_telefone1.is_not(None)))
        q = q.order_by(Company.capital_social.desc().nullslast()).limit(a.limit * 2)

        novos = 0
        batch = []
        for eid, capital in s.execute(q):
            if eid in enfileirados:
                continue
            prio = 50 if (capital or 0) >= 100000 else 100
            batch.append(Task(kind="enrich_establishment",
                              payload={"establishment_id": int(eid)},
                              status=TaskStatus.pendente, priority=prio))
            novos += 1
            if len(batch) >= 2000:
                s.add_all(batch); s.flush(); batch = []
            if novos >= a.limit:
                break
        if batch:
            s.add_all(batch)
    print(f"OK: {novos} tarefa(s) de enriquecimento enfileirada(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
