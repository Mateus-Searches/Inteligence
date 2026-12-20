"""Painel do sistema: dashboard de dados, estatísticas, exportações e conta."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_session
from app.engine.stats_service import build_stats
from app.models import AuditLog, User
from app.security.auth import current_user, hash_password, require_user, verify_password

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
    return JSONResponse(build_stats(session))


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

    <h2>Exportações / downloads</h2>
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

  const ex = await (await fetch('/exports')).json();
  const el = document.getElementById('exports');
  if(!ex.arquivos||!ex.arquivos.length){el.innerHTML='<div class="muted">Nenhuma exportação gerada ainda.</div>';}
  else{ tableRows(el, ex.arquivos, [
    {t:'Arquivo',k:'nome'},{t:'Linhas',k:'linhas',n:true,f:fmt},
    {t:'Tamanho',k:'tamanho',n:true},{t:'Gerado',k:'modificado',f:dt},
    {t:'',k:'nome',f:v=>`<a class="dl" href="/exports/${encodeURIComponent(v)}">Baixar</a>`}]); }
}
load().catch(e=>{document.getElementById('totais').innerHTML='<div class="c"><div class="k">Erro ao carregar</div><div class="s">'+e+'</div></div>';});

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
