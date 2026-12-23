"""Loop de worker autônomo (Seção 12). Roda no servidor (docker compose), sem Claude.

- Consome a fila `tasks` por prioridade, com vários workers em paralelo.
- Cada tarefa é atômica (SAVEPOINT): ou grava tudo, ou nada — e o status sempre
  é registrado.
- Retry com backoff; após esgotar as tentativas a tarefa vira `falhou` (DLQ).
- `bloqueada` para CAPTCHA/acesso restrito (não re-tenta).
- Recupera tarefas presas após reinício; honra pausa/retomada (arquivo-flag).
Handlers: import_cnpj, run_search, export, enrich_establishment.
"""
from __future__ import annotations

import datetime as dt
import os
import threading
import time
from pathlib import Path

from sqlalchemy import select

from app.db import session_scope
from app.models import Establishment, Export, Score, Search, Source, Task
from app.models.enums import TaskStatus
from app.worker.tasks import claim_next_task, recover_stale

POLL_SECONDS = 5
MAX_ATTEMPTS = int(os.getenv("WORKER_MAX_ATTEMPTS", "3"))
CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "4"))
PAUSE_FLAG = Path(os.getenv("WORKER_PAUSE_FLAG", "data/worker_paused.flag"))
# Reenriquecimento: não re-crawleia um lead cujo score é mais novo que isto.
REENRICH_MIN_DAYS = int(os.getenv("REENRICH_MIN_DAYS", "14"))


def _handle(session, task: Task) -> dict:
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
        return {}

    if kind == "run_search":
        from app.engine.search_runner import run_search
        search = session.scalar(select(Search).where(Search.id == task.search_id))
        if search is None:
            raise ValueError(f"search {task.search_id} não encontrada")
        run_search(session, search)
        return {}

    if kind == "export":
        from pathlib import Path as _Path

        from app.exports.leads_export import export_bytes
        p = payload
        fmt = p.get("fmt", "xlsx")
        data, _media, n = export_bytes(
            session, fmt=fmt, layout=p.get("layout", "padrao"),
            uf=p.get("uf"), municipio=p.get("municipio"),
            cnae_prefix=p.get("cnae_prefix"),
            min_confidence=p.get("min_confidence", 0.0),
            min_commercial=p.get("min_commercial", 0.0),
            only_active=True, only_with_contact=p.get("only_with_contact", True),
            com_site=p.get("com_site", False), com_whatsapp=p.get("com_whatsapp", False),
            com_email=p.get("com_email", False), capital_min=p.get("capital_min"),
            capital_max=p.get("capital_max"), max_rows=p.get("max_rows", 200000),
        )
        path = _Path(p["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        session.add(Export(search_id=task.search_id, format=fmt, filters=p,
                           row_count=n, file_path=str(path)))
        return {"rows": n}

    if kind == "enrich_establishment":
        return _handle_enrich(session, int(payload["establishment_id"]))

    if kind == "places_fallback":
        return _handle_places_fallback(session, int(payload["establishment_id"]))

    raise ValueError(f"sem handler para '{kind}'")


def _handle_places_fallback(session, eid: int) -> dict:
    from app.engine.places_fallback import places_fallback_for
    from app.sources.registry import seed_sources

    est = session.get(Establishment, eid)
    if est is None:
        return {"skipped": "inexistente"}
    seed_sources(session)
    src_id = session.scalar(select(Source.id).where(Source.key == "google_places"))
    res = places_fallback_for(session, est, source_id=src_id)
    if res.get("budget_exceeded"):
        # Cota diária esgotada: devolve a tarefa p/ amanhã sem consumir tentativa.
        return {"reschedule_hours": 20}
    return {}


def _handle_enrich(session, eid: int) -> dict:
    from app.engine.commercial_score import CommercialInput
    from app.engine.enrichment import enrich_establishment
    from app.engine.scoring_service import score_establishment
    from app.sources.registry import seed_sources
    from app.sources.website.crawler import Crawler

    est = session.get(Establishment, eid)
    if est is None:
        return {"skipped": "inexistente"}
    # Reenriquecimento: pula apenas se o score atual for recente (< REENRICH_MIN_DAYS).
    cur = session.scalar(select(Score).where(
        Score.establishment_id == eid, Score.is_current.is_(True)))
    if cur and cur.computed_at:
        idade = (dt.datetime.now(dt.timezone.utc) - cur.computed_at).days
        if idade < REENRICH_MIN_DAYS:
            return {"skipped": "recente"}

    seed_sources(session)
    src_id = session.scalar(select(Source.id).where(Source.key == "company_site"))
    summ = enrich_establishment(session, est, crawler=Crawler(), source_id=src_id)
    recent = bool(est.data_inicio_atividade
                  and (dt.date.today() - est.data_inicio_atividade).days <= 540)
    ci = CommercialInput(
        site_found=summ.get("site_found"), site_up=summ.get("site_found"),
        https=summ.get("https"), conversion_channel=summ.get("conversion_channel"),
        recently_opened=recent, segment_potential=0.6)
    score_establishment(session, est, commercial=ci)
    return {"blocked": bool(summ.get("blocked"))}


def run_once() -> bool:
    with session_scope() as s:
        task = claim_next_task(s)
        if task is None:
            return False
        result: dict = {}
        failed_exc: Exception | None = None
        try:
            with s.begin_nested():  # SAVEPOINT: writes do handler são atômicos
                result = _handle(s, task)
        except Exception as e:  # noqa: BLE001
            failed_exc = e

        if failed_exc is None and result.get("reschedule_hours"):
            # Reagendamento controlado (ex.: cota diária de API esgotada).
            task.status = TaskStatus.pendente
            task.scheduled_at = (dt.datetime.now(dt.timezone.utc)
                                 + dt.timedelta(hours=float(result["reschedule_hours"])))
        elif failed_exc is None:
            task.status = (TaskStatus.bloqueada if result.get("blocked")
                           else TaskStatus.concluida)
        elif task.attempts >= MAX_ATTEMPTS:
            task.status = TaskStatus.falhou  # DLQ
            task.last_error = f"{type(failed_exc).__name__}: {failed_exc}"[:2000]
        else:
            task.status = TaskStatus.pendente  # re-tenta com backoff
            task.scheduled_at = (dt.datetime.now(dt.timezone.utc)
                                 + dt.timedelta(minutes=5 * task.attempts))
            task.last_error = f"{type(failed_exc).__name__}: {failed_exc}"[:2000]
        task.finished_at = dt.datetime.now(dt.timezone.utc)
        return True


def _paused() -> bool:
    return PAUSE_FLAG.exists()


def _loop(idx: int) -> None:
    while True:
        try:
            if _paused():
                time.sleep(POLL_SECONDS)
                continue
            if not run_once():
                time.sleep(POLL_SECONDS)
        except Exception as e:  # loop nunca morre por causa de uma tarefa
            print(f"[worker {idx}] erro no loop: {type(e).__name__}: {e}", flush=True)
            time.sleep(POLL_SECONDS)


def main() -> None:
    try:
        with session_scope() as s:
            n = recover_stale(s)
        if n:
            print(f"recuperadas {n} tarefa(s) presa(s)", flush=True)
    except Exception as e:
        print(f"recover_stale falhou: {e}", flush=True)

    print(f"worker iniciado — {CONCURRENCY} thread(s), consumindo a fila", flush=True)
    threads = [threading.Thread(target=_loop, args=(i,), daemon=True)
               for i in range(max(1, CONCURRENCY))]
    for t in threads:
        t.start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
