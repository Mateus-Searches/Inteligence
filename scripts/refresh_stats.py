"""Recalcula o cache de estatísticas do painel (Seção 11/14).

Rodar por agendamento (ex.: de hora em hora) para o painel abrir instantâneo.
"""
from __future__ import annotations

import time

from app.db import session_scope
from app.engine.stats_service import refresh_cache


def main() -> int:
    t = time.time()
    with session_scope() as s:
        payload = refresh_cache(s)
    tot = payload.get("totais", {})
    print(
        f"OK cache atualizado em {round(time.time()-t,1)}s — "
        f"estab={tot.get('estabelecimentos')} ativos={tot.get('estabelecimentos_ativos')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
