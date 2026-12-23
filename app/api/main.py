"""Aplicação FastAPI — API REST + painel da plataforma.

A API serve o painel (login + dashboard de dados) e integrações. O trabalho
pesado de coleta roda nos workers/agendador, de forma autônoma, não dentro de
uma requisição HTTP nem via Claude.

Autenticação: a landing pública (/, /sobre) é servida pelo Caddy como arquivo
estático. Tudo que passa por esta API, exceto /health, /entrar e /sair, exige
sessão de login (ver app/security/auth.py). O /docs fica desativado em produção.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI

from app import __version__
from app.config import get_settings
from app.api.routes import auth, companies, crm, health, panel, searches
from app.security.auth import require_user

_settings = get_settings()
_is_prod = _settings.environment.lower() == "production"

app = FastAPI(
    title="Searches Intelligence API",
    version=__version__,
    description="Inteligência comercial B2B — Receita Federal, enriquecimento e scoring.",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)

# Públicos / autenticação
app.include_router(health.router, tags=["health"])
app.include_router(auth.router, tags=["auth"])

# Painel e dados — exigem login
app.include_router(panel.router, tags=["painel"])

# API v1 para integrações — autentica por Bearer token ou sessão (ver crm.require_api)
app.include_router(crm.router, tags=["api-v1"])
app.include_router(
    searches.router,
    prefix="/searches",
    tags=["searches"],
    dependencies=[Depends(require_user)],
)
app.include_router(
    companies.router,
    prefix="/leads",
    tags=["leads"],
    dependencies=[Depends(require_user)],
)
