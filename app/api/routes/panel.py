"""Painel do sistema: dashboard de dados, estatísticas, exportações e conta."""
from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.engine.stats_service import build_stats, read_cache, refresh_cache
from app.exports.leads_export import collect_rows, export_bytes
from app.models import AuditLog, Cnae, Establishment, Export, Task, User
from app.models.enums import TaskStatus
from app.security.auth import current_user, hash_password, require_user, verify_password

MAX_EXPORT_ROWS = 50000
ASYNC_MAX_EXPORT_ROWS = 200000  # export assíncrono (base grande) — Seção 15
PAUSE_FLAG = Path(os.getenv("WORKER_PAUSE_FLAG", "data/worker_paused.flag"))

router = APIRouter()

EXPORTS_DIR = Path("data/exports")


def _human_size(n: float) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _row_count(path: Path) -> int | None:
    try:
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8", errors="ignore") as fh:
                return max(sum(1 for _ in fh) - 1, 0)
        if path.suffix.lower() in (".xlsx", ".xlsm"):
            from openpyxl import load_workbook

            wb = load_workbook(path, read_only=True)
            ws = wb.active
            rows = max((ws.max_row or 1) - 1, 0)
            wb.close()
            return rows
    except Exception:
        return None
    return None


def _list_exports() -> list[dict]:
    if not EXPORTS_DIR.exists():
        return []
    items = []
    for p in sorted(
        EXPORTS_DIR.glob("*"), key=lambda x: x.stat().st_mtime, reverse=True
    ):
        if not p.is_file():
            continue
        st = p.stat()
        items.append(
            {
                "nome": p.name,
                "tamanho": _human_size(st.st_size),
                "modificado": dt.datetime.fromtimestamp(
                    st.st_mtime, dt.timezone.utc
                ).isoformat(),
                "linhas": _row_count(p),
            }
        )
    return items


# --- Dashboard (HTML) ----------------------------------------------------------
@router.get("/painel", response_class=HTMLResponse)
def painel(request: Request, session: Session = Depends(get_session)):
    user = current_user(request, session)
    if not user:
        return RedirectResponse("/entrar", status_code=303)
    return HTMLResponse(_DASHBOARD_HTML.replace("{{USER}}", user.name or user.email))


# --- Estatísticas (JSON) -------------------------------------------------------
@router.get("/api/stats")
def api_stats(
    _: User = Depends(require_user), session: Session = Depends(get_session)
) -> JSONResponse:
    # Serve o cache pré-calculado (instantâneo). Se não houver, calcula uma vez.
    cached = read_cache()
    if cached:
        return JSONResponse(cached)
    return JSONResponse(refresh_cache(session))


# --- Exportações ---------------------------------------------------------------
@router.get("/exports")
def exports_list(_: User = Depends(require_user)) -> JSONResponse:
    return JSONResponse({"arquivos": _list_exports()})


@router.get("/exports/{nome}")
def exports_download(
    nome: str,
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
):
    safe = Path(nome).name
    path = (EXPORTS_DIR / safe).resolve()
    base = EXPORTS_DIR.resolve()
    if base not in path.parents or not path.is_file():
        return JSONResponse({"detail": "Arquivo não encontrado"}, status_code=404)
    try:
        session.add(
            AuditLog(
                actor=user.email,
                action="download_export",
                detail={"arquivo": safe},
                created_at=dt.datetime.now(dt.timezone.utc),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    return FileResponse(path, filename=safe, media_type="application/octet-stream")


# --- Fila de processamento / workers (Seção 12) --------------------------------
@router.get("/api/fila")
def api_fila(
    _: User = Depends(require_user), session: Session = Depends(get_session)
) -> JSONResponse:
    counts = {s.value: 0 for s in TaskStatus}
    for st, n in session.execute(
        select(Task.status, func.count())
        .where(Task.kind == "enrich_establishment")
        .group_by(Task.status)
    ).all():
        counts[getattr(st, "value", st)] = int(n)
    uma_hora = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    por_hora = int(session.scalar(
        select(func.count()).select_from(Task).where(
            Task.kind == "enrich_establishment",
            Task.finished_at >= uma_hora,
            Task.status.in_([TaskStatus.concluida, TaskStatus.bloqueada]),
        )) or 0)
    return JSONResponse({"contadores": counts, "por_hora": por_hora,
                         "pausado": PAUSE_FLAG.exists()})


@router.post("/api/fila/pausar")
def api_fila_pausar(_: User = Depends(require_user)) -> JSONResponse:
    try:
        PAUSE_FLAG.parent.mkdir(parents=True, exist_ok=True)
        PAUSE_FLAG.write_text("paused")
    except Exception:
        pass
    return JSONResponse({"pausado": True})


@router.post("/api/fila/retomar")
def api_fila_retomar(_: User = Depends(require_user)) -> JSONResponse:
    try:
        PAUSE_FLAG.unlink(missing_ok=True)
    except Exception:
        pass
    return JSONResponse({"pausado": False})


@router.get("/api/custos")
def api_custos(
    _: User = Depends(require_user), session: Session = Depends(get_session)
) -> JSONResponse:
    """Monitor financeiro (Seção 17): consumo e custo estimado por fonte."""
    from app.config import get_settings
    from app.engine.places_fallback import budget_remaining, usage_today
    from app.models import Contact

    s = get_settings()
    unit = float(s.google_places_unit_cost_brl)
    usadas = usage_today()
    contatos_places = int(session.scalar(
        select(func.count()).select_from(Contact).where(Contact.method == "places_api")) or 0)
    custo_hoje = round(usadas * unit, 2)
    custo_por_contato = round(custo_hoje / contatos_places, 2) if contatos_places else None
    return JSONResponse({
        "places": {
            "habilitado": s.paid_sources_enabled and s.google_places_enabled,
            "teto_dia": int(s.google_places_daily_budget),
            "usadas_hoje": usadas,
            "restante_hoje": budget_remaining(),
            "custo_unitario_brl": unit,
            "custo_estimado_hoje_brl": custo_hoje,
            "contatos_obtidos": contatos_places,
            "custo_por_contato_brl": custo_por_contato,
        },
        "crawler": {"fonte": "site da empresa", "custo": "gratuito"},
    })


# --- Amostra dos leads mais qualificados (Seção 10) ----------------------------
@router.get("/api/leads/amostra")
def leads_amostra(
    limit: int = 15,
    _: User = Depends(require_user),
    session: Session = Depends(get_session),
) -> JSONResponse:
    rows = collect_rows(session, only_with_contact=True, max_rows=min(limit, 50))
    campos = [
        "razao_social", "nome_fantasia", "cidade", "uf", "score_confianca",
        "score_comercial", "qualidade_cadastral", "site",
        "telefone_prioritario", "whatsapp", "email", "resumo_comercial",
    ]
    return JSONResponse({"leads": [{k: r.get(k) for k in campos} for r in rows]})


# --- Montador de download (cidade/região/segmento, mais qualificados primeiro) --
@router.get("/api/export/opcoes")
def export_opcoes(
    uf: str | None = None,
    _: User = Depends(require_user),
    session: Session = Depends(get_session),
) -> JSONResponse:
    ufs = [
        {"uf": u, "total": int(n)}
        for u, n in session.execute(
            select(Establishment.uf, func.count())
            .where(Establishment.is_active.is_(True))
            .group_by(Establishment.uf)
            .order_by(func.count().desc())
        ).all()
        if u
    ]
    muni_q = select(Establishment.municipio_nome, func.count()).where(
        Establishment.is_active.is_(True)
    )
    seg_q = select(Establishment.cnae_principal, func.count()).where(
        Establishment.is_active.is_(True)
    )
    if uf:
        muni_q = muni_q.where(Establishment.uf == uf.upper())
        seg_q = seg_q.where(Establishment.uf == uf.upper())
    municipios = [
        {"municipio": m, "total": int(n)}
        for m, n in session.execute(
            muni_q.group_by(Establishment.municipio_nome)
            .order_by(func.count().desc())
            .limit(400)
        ).all()
        if m
    ]
    segmentos = []
    for code, n in session.execute(
        seg_q.group_by(Establishment.cnae_principal)
        .order_by(func.count().desc())
        .limit(40)
    ).all():
        if not code:
            continue
        c = session.get(Cnae, code)
        segmentos.append(
            {"cnae": code, "descricao": c.description if c else "", "total": int(n)}
        )
    return JSONResponse({"ufs": ufs, "municipios": municipios, "segmentos": segmentos})


@router.get("/api/exportar")
def exportar(
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    uf: str | None = None,
    municipio: str | None = None,
    cnae: str | None = None,
    min_confianca: float = 0.0,
    min_comercial: float = 0.0,
    somente_contato: bool = True,
    com_site: bool = False,
    com_whatsapp: bool = False,
    com_email: bool = False,
    capital_min: float | None = None,
    capital_max: float | None = None,
    formato: str = "xlsx",
    layout: str = "padrao",
):
    fmt = formato.lower()
    if fmt not in ("xlsx", "csv", "json"):
        fmt = "xlsx"
    if layout not in ("padrao", "bitrix", "unichat"):
        layout = "padrao"
    data, media, n = export_bytes(
        session,
        fmt=fmt,
        layout=layout,
        uf=uf or None,
        municipio=municipio or None,
        cnae_prefix=cnae or None,
        min_confidence=min_confianca,
        min_commercial=min_comercial,
        only_active=True,
        only_with_contact=somente_contato,
        com_site=com_site,
        com_whatsapp=com_whatsapp,
        com_email=com_email,
        capital_min=capital_min,
        capital_max=capital_max,
        max_rows=MAX_EXPORT_ROWS,
    )
    partes = [
        p
        for p in [(uf or ""), (municipio or "").replace(" ", "_"), (cnae or "")]
        if p
    ]
    base = "leads_" + ("_".join(partes) if partes else "base")
    fname = re.sub(r"[^A-Za-z0-9_.-]", "", base) + f".{fmt}"
    try:
        filtros = {
            "uf": uf, "municipio": municipio, "cnae": cnae,
            "min_confianca": min_confianca, "min_comercial": min_comercial,
            "somente_contato": somente_contato, "com_site": com_site,
            "com_whatsapp": com_whatsapp, "com_email": com_email,
            "capital_min": capital_min, "capital_max": capital_max,
            "formato": fmt, "layout": layout,
        }
        session.add(
            AuditLog(
                actor=user.email,
                action="export_download",
                detail={**filtros, "linhas": n},
                created_at=dt.datetime.now(dt.timezone.utc),
            )
        )
        session.add(
            Export(
                format=fmt,
                filters=filtros,
                min_confidence=min_confianca,
                row_count=n,
                created_by=user.id,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# --- Exportação assíncrona (bases grandes) + link temporário (Seção 15) ---------
@router.get("/api/exportar/async")
def exportar_async(
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    uf: str | None = None, municipio: str | None = None, cnae: str | None = None,
    min_confianca: float = 0.0, min_comercial: float = 0.0,
    somente_contato: bool = True, com_site: bool = False,
    com_whatsapp: bool = False, com_email: bool = False,
    capital_min: float | None = None, capital_max: float | None = None,
    formato: str = "xlsx", layout: str = "padrao",
) -> JSONResponse:
    fmt = formato.lower()
    if fmt not in ("xlsx", "csv", "json"):
        fmt = "xlsx"
    if layout not in ("padrao", "bitrix", "unichat"):
        layout = "padrao"
    partes = [p for p in [(uf or ""), (municipio or "").replace(" ", "_"), (cnae or "")] if p]
    base = "leads_" + ("_".join(partes) if partes else "base")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname = re.sub(r"[^A-Za-z0-9_.-]", "", base) + f"_{stamp}.{fmt}"
    payload = {
        "path": str(EXPORTS_DIR / fname), "fmt": fmt, "layout": layout,
        "uf": uf or None, "municipio": municipio or None, "cnae_prefix": cnae or None,
        "min_confidence": min_confianca, "min_commercial": min_comercial,
        "only_with_contact": somente_contato, "com_site": com_site,
        "com_whatsapp": com_whatsapp, "com_email": com_email,
        "capital_min": capital_min, "capital_max": capital_max,
        "max_rows": ASYNC_MAX_EXPORT_ROWS,
    }
    t = Task(kind="export", payload=payload, status=TaskStatus.pendente, priority=30)
    session.add(t)
    session.add(AuditLog(actor=user.email, action="export_async_enqueue",
                         detail={"arquivo": fname, **{k: payload[k] for k in
                                 ("uf", "municipio", "cnae_prefix", "fmt", "layout")}},
                         created_at=dt.datetime.now(dt.timezone.utc)))
    session.flush()
    return JSONResponse({"job": t.id, "arquivo": fname,
                         "status_url": f"/api/exportar/status/{t.id}"})


@router.get("/api/exportar/status/{job}")
def exportar_status(
    job: int, _: User = Depends(require_user), session: Session = Depends(get_session)
) -> JSONResponse:
    t = session.get(Task, job)
    if t is None or t.kind != "export":
        return JSONResponse({"detail": "Job não encontrado"}, status_code=404)
    st = getattr(t.status, "value", t.status)
    out: dict = {"status": st}
    if st == "concluida":
        from app.security.auth import make_download_token
        fname = Path((t.payload or {}).get("path", "")).name
        out["arquivo"] = fname
        out["download_url"] = f"/baixar/{make_download_token(fname)}"
        exp = session.scalar(select(Export).where(
            Export.file_path == (t.payload or {}).get("path")).order_by(Export.id.desc()))
        out["linhas"] = exp.row_count if exp else None
    elif st == "falhou":
        out["erro"] = (t.last_error or "")[:300]
    return JSONResponse(out)


@router.get("/baixar/{token}")
def baixar_token(token: str, session: Session = Depends(get_session)):
    """Download por LINK TEMPORÁRIO (sem login) — token assinado com validade."""
    from app.security.auth import read_download_token
    fname = read_download_token(token)
    if not fname:
        return JSONResponse({"detail": "Link inválido ou expirado"}, status_code=404)
    safe = Path(fname).name
    path = (EXPORTS_DIR / safe).resolve()
    if EXPORTS_DIR.resolve() not in path.parents or not path.is_file():
        return JSONResponse({"detail": "Arquivo não encontrado"}, status_code=404)
    try:
        session.add(AuditLog(actor="link_temporario", action="download_link",
                             detail={"arquivo": safe},
                             created_at=dt.datetime.now(dt.timezone.utc)))
        session.commit()
    except Exception:
        session.rollback()
    return FileResponse(path, filename=safe, media_type="application/octet-stream")


# --- Troca de senha ------------------------------------------------------------
class TrocaSenha(BaseModel):
    senha_atual: str
    nova_senha: str


@router.post("/api/trocar-senha")
def trocar_senha(
    body: TrocaSenha,
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
):
    if not verify_password(body.senha_atual, user.password_hash):
        return JSONResponse({"detail": "Senha atual incorreta."}, status_code=400)
    if len(body.nova_senha) < 8:
        return JSONResponse(
            {"detail": "A nova senha deve ter ao menos 8 caracteres."}, status_code=400
        )
    user.password_hash = hash_password(body.nova_senha)
    session.add(
        AuditLog(
            actor=user.email,
            action="trocar_senha",
            created_at=dt.datetime.now(dt.timezone.utc),
        )
    )
    session.commit()
    return JSONResponse({"ok": True})


_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Painel — Searches Intelligence</title>
<style>
  :root{--bg:#f6f7fb;--card:#fff;--ink:#0f172a;--soft:#475569;--faint:#94a3b8;
    --line:#e5e9f2;--brand:#2552e6;--brandink:#1b3fb0;--brandsoft:#eef2ff;--teal:#0ea5a5;
    --green:#16a34a;--amber:#d97706;--shadow:0 1px 2px rgba(15,23,42,.04),0 8px 24px rgba(15,23,42,.06)}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
  .bar{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid var(--line)}
  .bar .in{max-width:1120px;margin:0 auto;padding:0 20px;height:60px;display:flex;align-items:center;gap:12px}
  .logo{display:flex;align-items:center;gap:10px;font-weight:800;letter-spacing:-.02em}
  .mark{width:32px;height:32px;border-radius:9px;background:linear-gradient(135deg,var(--brand),#5b7cf0);
    display:grid;place-items:center;color:#fff}
  .logo small{display:block;font-weight:600;font-size:11px;color:var(--faint)}
  .who{margin-left:auto;display:flex;align-items:center;gap:14px;font-size:13px;color:var(--soft)}
  .who a{color:var(--brand);text-decoration:none;font-weight:700}
  .wrap{max-width:1120px;margin:0 auto;padding:26px 20px 60px}
  h2{font-size:14px;letter-spacing:.06em;text-transform:uppercase;color:var(--brand);margin:30px 0 12px}
  .cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
  .c{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;box-shadow:var(--shadow)}
  .c .k{font-size:12px;color:var(--faint);font-weight:700;text-transform:uppercase;letter-spacing:.04em}
  .c .v{font-size:27px;font-weight:800;letter-spacing:-.02em;margin-top:6px}
  .c .s{font-size:12px;color:var(--soft);margin-top:3px}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);overflow:hidden}
  .panel h3{margin:0;padding:15px 18px;border-bottom:1px solid var(--line);font-size:14px}
  .panel .body{padding:14px 18px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line)}
  th{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--faint)}
  td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
  .barrow{display:flex;align-items:center;gap:10px;margin:7px 0;font-size:13px}
  .barrow .lbl{width:120px;color:var(--soft);flex:0 0 auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .barrow .track{flex:1;background:#eef1f7;border-radius:6px;height:10px;overflow:hidden}
  .barrow .fill{height:100%;background:var(--brand);border-radius:6px}
  .barrow .num{width:64px;text-align:right;font-variant-numeric:tabular-nums;color:var(--ink);font-weight:600}
  .dl{display:inline-flex;align-items:center;gap:6px;color:var(--brand);text-decoration:none;font-weight:700}
  .muted{color:var(--faint)}
  .pill{display:inline-block;background:var(--brandsoft);color:var(--brandink);font-size:11px;font-weight:700;
    padding:2px 9px;border-radius:999px}
  .ok{color:var(--green);font-weight:700}
  .form-inline{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end}
  .form-inline label{font-size:12px;font-weight:700;color:var(--soft);display:block;margin-bottom:4px}
  .form-inline input{padding:9px 11px;border:1px solid var(--line);border-radius:9px;font-size:14px}
  .form-inline button{padding:10px 16px;border:0;border-radius:9px;background:var(--brand);color:#fff;font-weight:700;cursor:pointer}
  .msg{font-size:13px;margin-top:10px}
  .filtros{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
  .filtros label{font-size:12px;font-weight:700;color:var(--soft);display:block;margin-bottom:4px}
  .filtros select,.filtros input[type=text]{padding:9px 11px;border:1px solid var(--line);border-radius:9px;font-size:14px;background:#fff;max-width:280px}
  .filtros .chk{align-self:center;font-size:13px;color:var(--soft)}
  .filtros button{padding:10px 20px;border:0;border-radius:9px;background:var(--brand);color:#fff;font-weight:700;cursor:pointer}
  .filtros button:hover{background:var(--brandink)}
  @media(max-width:900px){.cards{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}}
</style></head><body>
  <div class="bar"><div class="in">
    <span class="logo"><span class="mark"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></span>
      <span>Searches Intelligence<small>Painel de dados</small></span></span>
    <span class="who"><span>Olá, {{USER}}</span><a href="/sair">Sair</a></span>
  </div></div>

  <div class="wrap">
    <h2>Visão geral dos dados</h2>
    <div class="cards" id="totais"><div class="c"><div class="k">Carregando…</div></div></div>
    <div class="cards" id="kpi2" style="margin-top:14px"></div>
    <div id="stats-ts" class="muted" style="font-size:12px;margin-top:8px"></div>

    <h2>Fila de processamento (workers)</h2>
    <div class="panel"><div class="body">
      <div id="fila" class="muted">Carregando…</div>
      <div style="margin-top:12px;display:flex;gap:10px">
        <button id="btn-pausar" class="filtros" style="padding:9px 16px;border:0;border-radius:9px;background:var(--amber);color:#fff;font-weight:700;cursor:pointer">Pausar workers</button>
        <button id="btn-retomar" class="filtros" style="padding:9px 16px;border:0;border-radius:9px;background:var(--green);color:#fff;font-weight:700;cursor:pointer">Retomar</button>
      </div>
    </div></div>

    <h2>Custos das fontes (monitor financeiro)</h2>
    <div class="panel"><div class="body"><div id="custos" class="muted">Carregando…</div></div></div>

    <h2>Dados importados da Receita Federal</h2>
    <div class="grid2">
      <div class="panel"><h3>Resumo da base</h3><div class="body" id="import-resumo">…</div></div>
      <div class="panel"><h3>Fontes de dados</h3><div class="body" id="fontes">…</div></div>
    </div>
    <div class="grid2" style="margin-top:16px">
      <div class="panel"><h3>Estabelecimentos por UF</h3><div class="body" id="por-uf">…</div></div>
      <div class="panel"><h3>Por situação cadastral</h3><div class="body" id="situacoes">…</div></div>
    </div>

    <h2>Enriquecimento e qualidade</h2>
    <div class="grid2">
      <div class="panel"><h3>Contatos por canal</h3><div class="body" id="canais">…</div></div>
      <div class="panel"><h3>Faixas de confiança</h3><div class="body" id="faixas">…</div></div>
    </div>

    <h2>Onde estão as empresas</h2>
    <div class="grid2">
      <div class="panel"><h3>Top municípios (ativos)</h3><div class="body" id="municipios">…</div></div>
      <div class="panel"><h3>Top segmentos (CNAE)</h3><div class="body" id="cnae">…</div></div>
    </div>

    <h2>Leads mais qualificados (amostra)</h2>
    <div class="panel"><div class="body" id="amostra">…</div></div>

    <h2>Baixar base (cidade, região, segmento)</h2>
    <div class="panel"><div class="body">
      <div class="filtros">
        <div><label>Estado (UF)</label><select id="f-uf"><option value="">Todos</option></select></div>
        <div><label>Cidade</label><select id="f-mun"><option value="">Todas</option></select></div>
        <div><label>Segmento (CNAE)</label><select id="f-cnae"><option value="">Todos</option></select></div>
        <div><label>Capital mínimo (R$)</label><input type="text" id="f-capital" placeholder="ex: 100000"></div>
        <div><label>Qualidade mínima</label><select id="f-conf">
          <option value="0">Todas</option>
          <option value="45">Necessita validação +</option>
          <option value="65">Moderada +</option>
          <option value="80" selected>Alta +</option>
          <option value="90">Muito alta</option></select></div>
        <div><label>Formato</label><select id="f-fmt"><option value="xlsx">Excel</option><option value="csv">CSV</option><option value="json">JSON</option></select></div>
        <div><label>Layout</label><select id="f-layout"><option value="padrao">Padrão</option><option value="bitrix">Bitrix24</option><option value="unichat">Unichat</option></select></div>
        <div class="chk"><label><input type="checkbox" id="f-contato" checked> Somente com contato</label></div>
        <div class="chk"><label><input type="checkbox" id="f-site"> Somente com site</label></div>
        <div><button id="f-baixar">Baixar</button></div>
        <div><button id="f-link" style="background:var(--brandsoft);color:var(--brandink)">Gerar arquivo grande (link)</button></div>
      </div>
      <div id="link-status" class="muted" style="margin-top:10px"></div>
      <div class="muted" style="margin-top:12px">Download direto: ordenado do <b>mais qualificado para o menos</b>, até 50 mil linhas. Para recortes maiores (até 200 mil), use <b>Gerar arquivo grande</b> — o servidor monta em segundo plano e devolve um <b>link temporário (24h)</b> para baixar ou compartilhar.</div>
    </div></div>

    <h2>Exportações já geradas</h2>
    <div class="panel"><div class="body" id="exports">…</div></div>

    <h2>Minha conta</h2>
    <div class="panel"><div class="body">
      <form class="form-inline" id="pwform">
        <div><label>Senha atual</label><input type="password" name="atual" required></div>
        <div><label>Nova senha (mín. 8)</label><input type="password" name="nova" required></div>
        <button type="submit">Trocar senha</button>
      </form>
      <div class="msg muted" id="pwmsg"></div>
    </div></div>
  </div>

<script>
const fmt = n => (n==null?'—':Number(n).toLocaleString('pt-BR'));
function bars(el, rows, labelKey, valKey){
  if(!rows||!rows.length){el.innerHTML='<div class="muted">Sem dados ainda.</div>';return;}
  const max = Math.max(...rows.map(r=>r[valKey]||0))||1;
  el.innerHTML = rows.map(r=>`<div class="barrow"><span class="lbl">${r[labelKey]??'—'}</span>
    <span class="track"><span class="fill" style="width:${Math.max(2,100*(r[valKey]||0)/max)}%"></span></span>
    <span class="num">${fmt(r[valKey])}</span></div>`).join('');
}
function tableRows(el, rows, cols){
  if(!rows||!rows.length){el.innerHTML='<div class="muted">Sem dados ainda.</div>';return;}
  el.innerHTML = `<table><thead><tr>${cols.map(c=>`<th class="${c.n?'n':''}">${c.t}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(r=>`<tr>${cols.map(c=>`<td class="${c.n?'n':''}">${c.f?c.f(r[c.k],r):(r[c.k]??'—')}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function dt(s){ if(!s) return '—'; const d=new Date(s); return d.toLocaleString('pt-BR'); }

async function load(){
  const s = await (await fetch('/api/stats')).json();
  const t = s.totais;
  document.getElementById('totais').innerHTML = [
    ['Empresas', t.empresas, 'raízes de CNPJ'],
    ['Estabelecimentos', t.estabelecimentos, fmt(t.estabelecimentos_ativos)+' ativos'],
    ['Sócios (QSA)', t.socios, 'CPF sempre mascarado'],
    ['Contatos', t.contatos, fmt(t.dominios)+' domínios'],
  ].map(([k,v,sub])=>`<div class="c"><div class="k">${k}</div><div class="v">${fmt(v)}</div><div class="s">${sub}</div></div>`).join('');

  const imp = s.importacoes, en = s.enriquecimento, q = s.qualidade;
  document.getElementById('import-resumo').innerHTML = `
    <table>
      <tr><td>Primeira carga</td><td class="n">${dt(imp.primeira_carga)}</td></tr>
      <tr><td>Última atualização</td><td class="n">${dt(imp.ultima_atualizacao)}</td></tr>
      <tr><td>UFs distintas</td><td class="n">${fmt(imp.ufs_distintas)}</td></tr>
      <tr><td>Com telefone (Receita)</td><td class="n">${fmt(q.rf_telefone)}</td></tr>
      <tr><td>Com e-mail (Receita)</td><td class="n">${fmt(q.rf_email)}</td></tr>
      <tr><td>Tamanho do banco</td><td class="n">${s.sistema.banco_tamanho||'—'}</td></tr>
    </table>`;
  tableRows(document.getElementById('fontes'), imp.fontes, [
    {t:'Fonte',k:'nome'},{t:'Tipo',k:'tipo'},
    {t:'Confiab.',k:'confiabilidade',n:true,f:v=>v!=null?(v*100).toFixed(0)+'%':'—'},
    {t:'Ativa',k:'ativa',f:v=>v?'<span class="ok">sim</span>':'não'},
  ]);
  bars(document.getElementById('por-uf'), imp && s.geografia.por_uf.slice(0,10), 'uf','total');
  bars(document.getElementById('situacoes'), q.situacoes, 'situacao','total');

  bars(document.getElementById('canais'), en.canais, 'canal','total');
  bars(document.getElementById('faixas'), q.faixas_confianca, 'faixa','total');

  tableRows(document.getElementById('municipios'), s.geografia.top_municipios, [
    {t:'Município',k:'municipio'},{t:'Ativos',k:'total',n:true,f:fmt}]);
  tableRows(document.getElementById('cnae'), s.segmentos.top_cnae, [
    {t:'CNAE',k:'cnae'},{t:'Descrição',k:'descricao'},{t:'Ativos',k:'total',n:true,f:fmt}]);

  // card ativos com % com contato
  const card = document.getElementById('totais');
  card.insertAdjacentHTML('beforeend',
    `<div class="c"><div class="k">Enriquecimento</div><div class="v">${en.pct_com_contato}%</div>
     <div class="s">${fmt(en.estab_com_contato)} estab. com contato</div></div>`);

  document.getElementById('kpi2').innerHTML = [
    ['Com WhatsApp', en.com_whatsapp, 'canais WhatsApp'],
    ['Com site', en.com_site, 'domínios identificados'],
    ['Alta confiança', en.alta_confianca, 'score ≥ 80'],
    ['Alto potencial', en.alto_potencial, 'comercial ≥ 70'],
  ].map(([k,v,sub])=>`<div class="c"><div class="k">${k}</div><div class="v">${fmt(v)}</div><div class="s">${sub}</div></div>`).join('');

  if(s.atualizado_em){ try{ document.getElementById('stats-ts').textContent = 'Indicadores atualizados em '+new Date(s.atualizado_em).toLocaleString('pt-BR'); }catch(e){} }

  const ex = await (await fetch('/exports')).json();
  const el = document.getElementById('exports');
  if(!ex.arquivos||!ex.arquivos.length){el.innerHTML='<div class="muted">Nenhuma exportação gerada ainda.</div>';}
  else{ tableRows(el, ex.arquivos, [
    {t:'Arquivo',k:'nome'},{t:'Linhas',k:'linhas',n:true,f:fmt},
    {t:'Tamanho',k:'tamanho',n:true},{t:'Gerado',k:'modificado',f:dt},
    {t:'',k:'nome',f:v=>`<a class="dl" href="/exports/${encodeURIComponent(v)}">Baixar</a>`}]); }
}
load().catch(e=>{document.getElementById('totais').innerHTML='<div class="c"><div class="k">Erro ao carregar</div><div class="s">'+e+'</div></div>';});

// ---- Fila de processamento ----
async function loadFila(){
  try{
    const f = await (await fetch('/api/fila')).json();
    const c = f.contadores||{};
    const el = document.getElementById('fila');
    const chip = (lbl,v,cor)=>`<span class="pill" style="background:${cor||'var(--brandsoft)'};color:${cor?'#fff':'var(--brandink)'}">${lbl}: ${fmt(v||0)}</span>`;
    el.innerHTML = (f.pausado?'<span class="pill" style="background:#fdeaea;color:#b91c1c">PAUSADO</span> ':'')
      + chip('pendentes',c.pendente)
      + chip('em andamento',c.em_andamento,'var(--brand)')
      + chip('concluídas',c.concluida,'var(--green)')
      + chip('bloqueadas',c.bloqueada,'var(--amber)')
      + chip('falhas (DLQ)',c.falhou,'#dc2626')
      + ` &nbsp; <span class="muted">${fmt(f.por_hora)} processadas/última hora</span>`;
  }catch(e){ document.getElementById('fila').textContent='Não foi possível carregar a fila.'; }
}
document.getElementById('btn-pausar').addEventListener('click', async()=>{ await fetch('/api/fila/pausar',{method:'POST'}); loadFila(); });
document.getElementById('btn-retomar').addEventListener('click', async()=>{ await fetch('/api/fila/retomar',{method:'POST'}); loadFila(); });
loadFila(); setInterval(loadFila, 15000);

// ---- Custos das fontes ----
async function loadCustos(){
  try{
    const d = (await (await fetch('/api/custos')).json()).places||{};
    const brl = v => (v==null?'—':('R$ '+Number(v).toFixed(2).replace('.',',')));
    const chip = (lbl,v,cor)=>`<span class="pill" style="background:${cor||'var(--brandsoft)'};color:${cor?'#fff':'var(--brandink)'}">${lbl}: ${v}</span>`;
    const el = document.getElementById('custos');
    const st = d.habilitado ? chip('Places ativo',' ','var(--green)') : '<span class="pill" style="background:#eee;color:#555">Places desligado</span>';
    el.innerHTML = st
      + chip('consultas hoje', `${fmt(d.usadas_hoje)} / ${fmt(d.teto_dia)}`)
      + chip('custo estimado hoje', brl(d.custo_estimado_hoje_brl), 'var(--brand)')
      + chip('contatos via Places', fmt(d.contatos_obtidos))
      + chip('custo por contato', brl(d.custo_por_contato_brl))
      + ` &nbsp; <span class="muted">crawler de sites: gratuito · custo unitário Places ${brl(d.custo_unitario_brl)} (estimado)</span>`;
  }catch(e){ document.getElementById('custos').textContent='Não foi possível carregar os custos.'; }
}
loadCustos(); setInterval(loadCustos, 60000);

// ---- Amostra de leads ----
(async function(){
  try{
    const r = await (await fetch('/api/leads/amostra?limit=15')).json();
    const el = document.getElementById('amostra');
    if(!r.leads || !r.leads.length){ el.innerHTML='<div class="muted">Ainda não há leads com contato. Assim que o enriquecimento avançar, os melhores aparecem aqui.</div>'; return; }
    el.innerHTML = r.leads.map(l=>`
      <div style="padding:12px 0;border-bottom:1px solid var(--line)">
        <div style="display:flex;gap:10px;align-items:baseline;flex-wrap:wrap">
          <b>${l.nome_fantasia || l.razao_social || '—'}</b>
          <span class="muted">${l.cidade||''} ${l.uf||''}</span>
          <span class="pill">conf ${fmt(l.score_confianca)}</span>
          <span class="pill">pot ${fmt(l.score_comercial)}</span>
          <span class="pill">cad ${fmt(l.qualidade_cadastral)}</span>
        </div>
        <div style="font-size:13px;color:var(--soft);margin-top:4px">${l.resumo_comercial||''}</div>
        <div style="font-size:12.5px;color:var(--faint);margin-top:3px">
          ${[l.telefone_prioritario, l.whatsapp && ('WhatsApp '+l.whatsapp), l.email, l.site].filter(Boolean).join(' · ')}
        </div>
      </div>`).join('');
  }catch(e){ document.getElementById('amostra').innerHTML='<div class="muted">Não foi possível carregar a amostra.</div>'; }
})();

// ---- Montador de download ----
async function loadOpcoes(uf){
  const q = uf ? ('?uf='+encodeURIComponent(uf)) : '';
  const o = await (await fetch('/api/export/opcoes'+q)).json();
  if(!uf){
    document.getElementById('f-uf').innerHTML='<option value="">Todos os estados</option>'+
      (o.ufs||[]).map(u=>`<option value="${u.uf}">${u.uf} (${fmt(u.total)})</option>`).join('');
  }
  document.getElementById('f-mun').innerHTML='<option value="">Todas as cidades</option>'+
    (o.municipios||[]).map(m=>`<option value="${m.municipio}">${m.municipio} (${fmt(m.total)})</option>`).join('');
  document.getElementById('f-cnae').innerHTML='<option value="">Todos os segmentos</option>'+
    (o.segmentos||[]).map(s=>`<option value="${s.cnae}">${s.cnae} — ${s.descricao} (${fmt(s.total)})</option>`).join('');
}
document.getElementById('f-uf').addEventListener('change', e=>loadOpcoes(e.target.value));
function exportParams(){
  const p=new URLSearchParams();
  const uf=document.getElementById('f-uf').value; if(uf)p.set('uf',uf);
  const mun=document.getElementById('f-mun').value; if(mun)p.set('municipio',mun);
  const cnae=document.getElementById('f-cnae').value; if(cnae)p.set('cnae',cnae);
  const cap=(document.getElementById('f-capital').value||'').replace(/[^0-9]/g,''); if(cap)p.set('capital_min',cap);
  p.set('min_confianca',document.getElementById('f-conf').value);
  p.set('somente_contato',document.getElementById('f-contato').checked);
  p.set('com_site',document.getElementById('f-site').checked);
  p.set('formato',document.getElementById('f-fmt').value);
  p.set('layout',document.getElementById('f-layout').value);
  return p;
}
document.getElementById('f-baixar').addEventListener('click', ()=>{
  window.location = '/api/exportar?'+exportParams().toString();
});
document.getElementById('f-link').addEventListener('click', async ()=>{
  const el=document.getElementById('link-status');
  el.innerHTML='Gerando arquivo em segundo plano…';
  try{
    const r=await (await fetch('/api/exportar/async?'+exportParams().toString())).json();
    if(!r.job){ el.textContent='Não foi possível iniciar a geração.'; return; }
    const poll=async()=>{
      const s=await (await fetch(r.status_url)).json();
      if(s.status==='concluida'){
        el.innerHTML=`<b>Pronto!</b> ${s.linhas!=null?fmt(s.linhas)+' linhas · ':''}`
          +`<a href="${s.download_url}">baixar arquivo</a> `
          +`<span class="muted">(link válido por 24h — pode compartilhar)</span>`;
      }else if(s.status==='falhou'){ el.textContent='Falha ao gerar: '+(s.erro||''); }
      else{ el.innerHTML='Gerando… <span class="muted">('+s.status+')</span>'; setTimeout(poll,3000); }
    };
    setTimeout(poll,2000);
  }catch(e){ el.textContent='Erro ao solicitar a geração.'; }
});
loadOpcoes('').catch(()=>{});

document.getElementById('pwform').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const f=e.target, msg=document.getElementById('pwmsg');
  const r = await fetch('/api/trocar-senha',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({senha_atual:f.atual.value,nova_senha:f.nova.value})});
  const d = await r.json();
  if(r.ok){msg.textContent='Senha alterada com sucesso.';msg.className='msg ok';f.reset();}
  else{msg.textContent=d.detail||'Erro ao trocar senha.';msg.className='msg';msg.style.color='#b91c1c';}
});
</script>
</body></html>"""
