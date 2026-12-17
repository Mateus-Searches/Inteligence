"""Loop de worker autônomo. Roda no servidor (docker compose), sem Claude.

Consome a fila `tasks` por prioridade e executa o handler correspondente, com
registro de erro por tarefa. Handlers ativos: import_cnpj, run_search, export.
"""
from __future__ import annotations

import datetime as dt
import time

from sqlalchemy import select

from app.db import session_scope
from app.models import Export, Search, Task
from app.models.enums import TaskStatus
from app.worker.tasks import claim_next_task

POLL_SECONDS = 5


def _handle(session, task: Task) -> None:
    payload = dict(task.payload or {})
    kind = task.kind

    if kind == "import_cnpj":
        from app.sources.cnpj_rf import importer as imp
        flt = imp.ImportFilter(
            ufs=set(payload.get("ufs", [])),
            cnae_prefixes=tuple(payload.get("cnae_prefixes", [])),
            municipio_codes=set(payload.get("municipio_codes", [])),
            only_active=payload.get("only_active", False),
        )
        if payload.get("cnaes_path") or payload.get("municipios_path"):
            imp.import_reference(session, cnaes_path=payload.get("cnaes_path"),
                                 municipios_path=payload.get("municipios_path"))
        st = imp.import_estabelecimentos(session, payload["estabelecimentos_path"], flt)
        allowed = st["basicos"]
        if payload.get("empresas_path"):
            imp.import_empresas(session, payload["empresas_path"], allowed)
        if payload.get("socios_path"):
            imp.import_socios(session, payload["socios_path"], allowed)
        if payload.get("simples_path"):
            imp.import_simples(session, payload["simples_path"], allowed)

    elif kind == "run_search":
        from app.engine.search_runner import run_search
        search = session.scalar(select(Search).where(Search.id == task.search_id))
        if search is None:
            raise ValueError(f"search {task.search_id} não encontrada")
        run_search(session, search)

    elif kind == "export":
        from app.exports.leads_export import export_leads
        path = payload["path"]
        fmt = payload.get("fmt", "xlsx")
        filt = {k: payload.get(k) for k in ("uf", "cnae_prefix", "min_confidence", "only_active")
                if payload.get(k) is not None}
        n = export_leads(session, path, fmt=fmt, **filt)
        session.add(Export(search_id=task.search_id, format=fmt, filters=filt,
                           row_count=n, file_path=str(path)))
    else:
        raise ValueError(f"sem handler para '{kind}'")


def run_once() -> bool:
    with session_scope() as s:
        task = claim_next_task(s)
        if task is None:
            return False
        try:
            _handle(s, task)
            task.status = TaskStatus.concluida
        except Exception as e:  # registra e segue
            task.status = TaskStatus.falhou
            task.last_error = f"{type(e).__name__}: {e}"[:2000]
        task.finished_at = dt.datetime.now(dt.timezone.utc)
        return True


def main() -> None:
    print("worker iniciado — consumindo a fila (Ctrl+C para sair)")
    while True:
        if not run_once():
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
