"""Aplicação FastAPI — API REST da plataforma.

Esta API serve o dashboard e integrações (CRM/webhooks). O trabalho pesado de
coleta roda nos workers/agendador, de forma autônoma, não dentro de uma
requisição HTTP nem via Claude.
"""
from __future__ import annotations

from fastapi import FastAPI

from app import __version__
from app.api.routes import companies, health, searches

app = FastAPI(
    title="Searches Intelligence API",
    version=__version__,
    description="Inteligência comercial B2B — Receita Federal, enriquecimento e scoring.",
)

app.include_router(health.router, tags=["health"])
app.include_router(searches.router, prefix="/searches", tags=["searches"])
app.include_router(companies.router, prefix="/leads", tags=["leads"])
