"""Rotas de autenticação do painel: /entrar e /sair."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import AuditLog, User
from app.security.auth import (
    COOKIE_NAME,
    SESSION_TTL_SECONDS,
    make_session_token,
    verify_password,
)

router = APIRouter()


def _login_page(error: str = "") -> str:
    aviso = (
        f'<div class="erro">{error}</div>' if error else ""
    )
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Entrar — Searches Intelligence</title>
<style>
  *{{box-sizing:border-box}}
  body{{margin:0;min-height:100vh;display:grid;place-items:center;
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
    background:linear-gradient(135deg,#17224a,#20306b);color:#0f172a}}
  .card{{background:#fff;width:100%;max-width:380px;border-radius:18px;padding:34px 30px;
    box-shadow:0 20px 60px rgba(15,23,42,.35)}}
  .brand{{display:flex;align-items:center;gap:11px;margin-bottom:22px}}
  .mark{{width:38px;height:38px;border-radius:10px;background:linear-gradient(135deg,#2552e6,#5b7cf0);
    display:grid;place-items:center;color:#fff}}
  .brand b{{font-size:17px;letter-spacing:-.02em}}
  .brand small{{display:block;color:#94a3b8;font-weight:600;font-size:11px}}
  h1{{font-size:19px;margin:0 0 4px}}
  p.sub{{margin:0 0 20px;color:#64748b;font-size:13.5px}}
  label{{display:block;font-size:12.5px;font-weight:700;color:#475569;margin:14px 0 6px}}
  input{{width:100%;padding:11px 13px;border:1px solid #e2e8f0;border-radius:10px;font-size:15px;outline:none}}
  input:focus{{border-color:#2552e6;box-shadow:0 0 0 3px rgba(37,82,230,.15)}}
  button{{width:100%;margin-top:22px;padding:12px;border:0;border-radius:10px;background:#2552e6;color:#fff;
    font-size:15px;font-weight:700;cursor:pointer}}
  button:hover{{background:#1b3fb0}}
  .erro{{background:#fdeaea;color:#b91c1c;border:1px solid #f5c2c2;padding:10px 12px;border-radius:10px;
    font-size:13px;margin-bottom:6px}}
  .foot{{margin-top:18px;text-align:center;font-size:12px;color:#94a3b8}}
  a.back{{color:#2552e6;text-decoration:none;font-weight:600}}
</style></head><body>
  <form class="card" method="post" action="/entrar">
    <div class="brand">
      <span class="mark"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></span>
      <span><b>Searches Intelligence</b><small>Painel de dados</small></span>
    </div>
    <h1>Entrar</h1>
    <p class="sub">Acesse o painel de inteligência comercial.</p>
    {aviso}
    <label>E-mail</label>
    <input type="email" name="email" autocomplete="username" required autofocus>
    <label>Senha</label>
    <input type="password" name="senha" autocomplete="current-password" required>
    <button type="submit">Entrar</button>
    <div class="foot"><a class="back" href="/">&larr; Voltar à apresentação</a></div>
  </form>
</body></html>"""


@router.get("/entrar", response_class=HTMLResponse)
def login_page() -> HTMLResponse:
    return HTMLResponse(_login_page())


@router.post("/entrar")
def login(
    request: Request,
    email: str = Form(...),
    senha: str = Form(...),
    session: Session = Depends(get_session),
):
    user = session.scalar(
        select(User).where(User.email == email.strip().lower())
    )
    if not user or not user.is_active or not verify_password(senha, user.password_hash):
        return HTMLResponse(
            _login_page("E-mail ou senha inválidos."), status_code=401
        )

    token = make_session_token(user.id)
    response = RedirectResponse("/painel", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )
    try:
        session.add(
            AuditLog(
                actor=user.email,
                action="login",
                created_at=dt.datetime.now(dt.timezone.utc),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
    return response


@router.get("/sair")
def logout() -> RedirectResponse:
    response = RedirectResponse("/entrar", status_code=303)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response
