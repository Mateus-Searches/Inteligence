"""Enfileira fallback via Google Places p/ leads SEM telefone (Seção 2/3).

Alvo: estabelecimentos ativos cujo crawler não obteve telefone (site bloqueado,
inexistente ou sem contato publicado) e que ainda não têm contato vindo do
Places. Fonte oficial e paga — por segurança só enfileira quando o conector
está AUTORIZADO (paid_sources_enabled + google_places_enabled + chave). Sem
autorização, não enfileira nada e explica o que falta. Idempotente.

Uso (no container api), após autorizar o Places:
  python -m scripts.enqueue_places_fallback --uf GO --min-capital 100000 --limit 300
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from app.db import session_scope
from app.models import Company, Contact, Establishment, Task
from app.models.enums import ContactKind, TaskStatus
from app.sources.places.client import PlacesClient


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf")
    ap.add_argument("--municipio")
    ap.add_argument("--min-capital", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--force", action="store_true",
                    help="enfileira mesmo com o conector inerte (as tarefas só rodam quando autorizado)")
    a = ap.parse_args()

    if not PlacesClient().enabled() and not a.force:
        print("Places INERTE — nada enfileirado. Para ativar, defina no .env do VPS: "
              "PAID_SOURCES_ENABLED=true, GOOGLE_PLACES_ENABLED=true, "
              "GOOGLE_PLACES_DAILY_BUDGET=<nº de consultas/dia> (a chave já está configurada), "
              "reinicie api+worker e rode este planner novamente.")
        return 0

    with session_scope() as s:
        enfileirados: set[int] = set()
        for t in s.scalars(select(Task).where(
                Task.kind == "places_fallback",
                Task.status.in_([TaskStatus.pendente, TaskStatus.em_andamento]))):
            try:
                enfileirados.add(int((t.payload or {}).get("establishment_id")))
            except (TypeError, ValueError):
                pass

        q = (select(Establishment.id, Company.capital_social)
             .join(Company, Company.id == Establishment.company_id)
             .where(
                 Establishment.is_active.is_(True),
                 Company.capital_social >= a.min_capital,
                 # sem telefone conhecido
                 ~select(Contact.id).where(
                     Contact.establishment_id == Establishment.id,
                     Contact.kind == ContactKind.telefone).exists(),
                 # ainda não buscado no Places
                 ~select(Contact.id).where(
                     Contact.establishment_id == Establishment.id,
                     Contact.method == "places_api").exists(),
             ))
        if a.uf:
            q = q.where(Establishment.uf == a.uf.upper())
        if a.municipio:
            q = q.where(Establishment.municipio_nome == a.municipio.upper())
        q = q.order_by(Company.capital_social.desc().nullslast()).limit(a.limit * 2)

        novos = 0
        batch = []
        for eid, capital in s.execute(q):
            if eid in enfileirados:
                continue
            prio = 60 if (capital or 0) >= 100000 else 110
            batch.append(Task(kind="places_fallback",
                              payload={"establishment_id": int(eid)},
                              status=TaskStatus.pendente, priority=prio))
            novos += 1
            if len(batch) >= 1000:
                s.add_all(batch); s.flush(); batch = []
            if novos >= a.limit:
                break
        if batch:
            s.add_all(batch)
    print(f"OK: {novos} tarefa(s) de fallback Places enfileirada(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
