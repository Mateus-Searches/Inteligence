"""Retenção de dados operacionais (Seção 16) — enxuga logs e fila concluída.

Por padrão é DRY-RUN (só conta). Use --apply para apagar de fato. Não toca em
empresas, estabelecimentos, contatos ou scores — só em registros operacionais:
- AuditLog mais antigo que --days-audit (padrão 180)
- Tasks concluídas/falhadas/bloqueadas mais antigas que --days-tasks (padrão 30)

Uso (no container api):
  python -m scripts.retention                 # dry-run
  python -m scripts.retention --apply
"""
from __future__ import annotations

import argparse
import datetime as dt

from sqlalchemy import delete, func, select

from app.db import session_scope
from app.models import AuditLog, Task
from app.models.enums import TaskStatus


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days-audit", type=int, default=180)
    ap.add_argument("--days-tasks", type=int, default=30)
    ap.add_argument("--apply", action="store_true", help="apaga de fato (sem isto é dry-run)")
    a = ap.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    corte_audit = now - dt.timedelta(days=a.days_audit)
    corte_tasks = now - dt.timedelta(days=a.days_tasks)
    term = [TaskStatus.concluida, TaskStatus.falhou, TaskStatus.bloqueada]

    with session_scope() as s:
        n_audit = s.scalar(select(func.count()).select_from(AuditLog)
                           .where(AuditLog.created_at < corte_audit)) or 0
        n_tasks = s.scalar(select(func.count()).select_from(Task)
                           .where(Task.status.in_(term),
                                  Task.finished_at.is_not(None),
                                  Task.finished_at < corte_tasks)) or 0
        if a.apply:
            s.execute(delete(AuditLog).where(AuditLog.created_at < corte_audit))
            s.execute(delete(Task).where(Task.status.in_(term),
                                         Task.finished_at.is_not(None),
                                         Task.finished_at < corte_tasks))
            print(f"APLICADO — AuditLog removidos={n_audit} Tasks removidas={n_tasks}")
        else:
            print(f"DRY-RUN — removeria AuditLog={n_audit} (>{a.days_audit}d) "
                  f"Tasks={n_tasks} (>{a.days_tasks}d). Use --apply para efetivar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
