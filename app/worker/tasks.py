"""Esqueleto dos workers autônomos (Fase 6/13).

Em produção, um loop de worker consome a tabela `tasks` (ou Redis/Celery),
executa a etapa (import_cnpj, run_search, crawl_site, enrich, score...) com
retry/backoff e circuit breaker, e grava checkpoints — tudo sem Claude.
Este módulo define o contrato; a execução completa entra na Fase 6.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Task
from app.models.enums import TaskStatus

HANDLERS: dict[str, str] = {
    "import_cnpj": "app.sources.cnpj_rf.importer",
    "run_search": "app.engine.search_runner (Fase 6)",
    "crawl_site": "app.sources.website.crawler (Fase 3)",
    "enrich": "app.engine.enrichment (Fase 4)",
    "score": "app.engine.scoring_service",
}


def claim_next_task(session: Session) -> Task | None:
    """Pega a próxima tarefa pendente por prioridade (FOR UPDATE SKIP LOCKED em PG)."""
    stmt = (
        select(Task).where(Task.status == TaskStatus.pendente)
        .order_by(Task.priority.asc(), Task.id.asc()).limit(1)
        .with_for_update(skip_locked=True)
    )
    task = session.scalar(stmt)
    if task:
        task.status = TaskStatus.em_andamento
        task.started_at = dt.datetime.now(dt.timezone.utc)
        task.attempts += 1
        session.flush()
    return task
