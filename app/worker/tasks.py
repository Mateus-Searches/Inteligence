"""Fila de tarefas dos workers autônomos (Seção 12).

Consome a tabela `tasks` por prioridade com FOR UPDATE SKIP LOCKED (permite
vários workers em paralelo sem pegar a mesma tarefa). Respeita `scheduled_at`
(backoff de retry) e oferece recuperação de tarefas presas após reinício.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.models import Task
from app.models.enums import TaskStatus

HANDLERS = ("import_cnpj", "run_search", "export", "enrich_establishment", "score")


def claim_next_task(session: Session) -> Task | None:
    """Pega a próxima tarefa pendente e pronta (scheduled_at vencido), por prioridade."""
    now = dt.datetime.now(dt.timezone.utc)
    stmt = (
        select(Task)
        .where(
            Task.status == TaskStatus.pendente,
            or_(Task.scheduled_at.is_(None), Task.scheduled_at <= now),
        )
        .order_by(Task.priority.asc(), Task.id.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    task = session.scalar(stmt)
    if task:
        task.status = TaskStatus.em_andamento
        task.started_at = now
        task.attempts += 1
        session.flush()
    return task


def recover_stale(session: Session, older_than_minutes: int = 30) -> int:
    """Devolve à fila tarefas 'em_andamento' presas (worker reiniciou no meio)."""
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=older_than_minutes)
    res = session.execute(
        update(Task)
        .where(Task.status == TaskStatus.em_andamento, Task.started_at < cutoff)
        .values(status=TaskStatus.pendente)
    )
    return res.rowcount or 0
