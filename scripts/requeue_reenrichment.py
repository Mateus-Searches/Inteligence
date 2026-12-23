"""Reenriquecimento automático (Seção 13).

Reenfileira leads cujo score ficou velho, por faixa:
  - alto potencial/confiança (commercial>=70 ou confidence>=80): a cada 15 dias;
  - regulares: a cada 90 dias.
Só empresas ativas. Idempotente (não duplica o que já está na fila). O worker,
com o enriquecimento idempotente, atualiza os dados sem duplicar.

Uso (no container api):  python -m scripts.requeue_reenrichment --limit 10000
"""
from __future__ import annotations

import argparse
import datetime as dt

from sqlalchemy import and_, or_, select

from app.db import session_scope
from app.models import Establishment, Score, Task
from app.models.enums import TaskStatus


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=10000)
    ap.add_argument("--high-days", type=int, default=15)
    ap.add_argument("--regular-days", type=int, default=90)
    a = ap.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    hi_cut = now - dt.timedelta(days=a.high_days)
    reg_cut = now - dt.timedelta(days=a.regular_days)

    with session_scope() as s:
        enfileirados: set[int] = set()
        for t in s.scalars(select(Task).where(
                Task.kind == "enrich_establishment",
                Task.status.in_([TaskStatus.pendente, TaskStatus.em_andamento]))):
            try:
                enfileirados.add(int((t.payload or {}).get("establishment_id")))
            except (TypeError, ValueError):
                pass

        alto = or_(Score.commercial >= 70, Score.confidence >= 80)
        q = (select(Establishment.id, Score.commercial, Score.confidence)
             .join(Score, (Score.establishment_id == Establishment.id)
                   & (Score.is_current.is_(True)))
             .where(Establishment.is_active.is_(True),
                    or_(and_(alto, Score.computed_at < hi_cut),
                        Score.computed_at < reg_cut))
             .order_by(Score.commercial.desc().nullslast())
             .limit(a.limit * 2))

        novos = 0
        batch = []
        for eid, com, conf in s.execute(q):
            if eid in enfileirados:
                continue
            prio = 40 if ((com or 0) >= 70 or (conf or 0) >= 80) else 90
            batch.append(Task(kind="enrich_establishment",
                              payload={"establishment_id": int(eid), "refresh": True},
                              status=TaskStatus.pendente, priority=prio))
            novos += 1
            if len(batch) >= 2000:
                s.add_all(batch); s.flush(); batch = []
            if novos >= a.limit:
                break
        if batch:
            s.add_all(batch)
    print(f"OK: {novos} lead(s) reenfileirado(s) para reenriquecimento.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
