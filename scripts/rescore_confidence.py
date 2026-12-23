"""Recalcula a CONFIANÇA dos scores atuais a partir dos contatos já coletados.

Aplica a calibração sem re-crawlear e sem alterar o score comercial. Processa em
lotes (cada lote com seu commit). Idempotente.

Uso (no container api):
  python -m scripts.rescore_confidence [--uf GO] [--chunk 1000]
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from app.db import session_scope
from app.engine.scoring_service import _best_contact_confidence
from app.models import Establishment, Score


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf")
    ap.add_argument("--chunk", type=int, default=1000)
    a = ap.parse_args()

    with session_scope() as s:
        q = select(Score.id).where(Score.is_current.is_(True))
        if a.uf:
            q = q.join(Establishment, Establishment.id == Score.establishment_id)\
                 .where(Establishment.uf == a.uf.upper())
        ids = [r for r in s.scalars(q)]

    total = len(ids)
    feitos = 0
    for i in range(0, total, a.chunk):
        lote = ids[i:i + a.chunk]
        with session_scope() as s:
            for sc in s.scalars(select(Score).where(Score.id.in_(lote))):
                est = s.get(Establishment, sc.establishment_id)
                if est is None:
                    continue
                conf = _best_contact_confidence(s, est)
                sc.confidence = conf["score"]
                sc.confidence_band = conf["band"]
                sc.confidence_breakdown = conf["breakdown"]
                feitos += 1
        print(f"  ...{feitos}/{total}", flush=True)
    print(f"OK rescore confiança — {feitos} scores recalculados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
