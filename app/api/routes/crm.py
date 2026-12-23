"""API v1 para integrações externas (Bitrix24, Unichat, n8n, webhooks) — Seção 19.

Autenticação: header `Authorization: Bearer <CRM_API_TOKEN>` OU a sessão de
login do painel. Entrega leads qualificados, com os mais qualificados primeiro,
usando os mesmos filtros da exportação. Toda consulta é auditada.
"""
from __future__ import annotations

import datetime as dt
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.exports.leads_export import collect_rows
from app.models import AuditLog
from app.security.auth import current_user

router = APIRouter()

MAX_PAGE = 2000


def require_api(
    request: Request,
    authorization: str | None = Header(None),
    session: Session = Depends(get_session),
) -> str:
    token = get_settings().crm_api_token
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization.split(" ", 1)[1].strip()
        if token and hmac.compare_digest(provided, token):
            return "token"
    if current_user(request, session):
        return "sessao"
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não autenticado. Use 'Authorization: Bearer <token>' ou o login do painel.",
    )


@router.get("/api/v1")
def v1_doc(_: str = Depends(require_api)) -> JSONResponse:
    return JSONResponse({
        "versao": "v1",
        "autenticacao": "Authorization: Bearer <CRM_API_TOKEN>",
        "endpoints": {
            "GET /api/v1/leads": {
                "descricao": "Leads qualificados (mais qualificados primeiro).",
                "filtros": [
                    "uf", "municipio", "cnae", "min_confianca", "min_comercial",
                    "somente_contato", "com_site", "com_whatsapp", "com_email",
                    "capital_min", "capital_max", "limit (máx 2000)", "offset",
                ],
            },
        },
    })


@router.get("/api/v1/leads")
def v1_leads(
    request: Request,
    auth: str = Depends(require_api),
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
    limit: int = 100,
    offset: int = 0,
) -> JSONResponse:
    limit = max(1, min(limit, MAX_PAGE))
    offset = max(0, offset)
    leads = collect_rows(
        session,
        uf=uf or None, municipio=municipio or None, cnae_prefix=cnae or None,
        min_confidence=min_confianca, min_commercial=min_comercial, only_active=True,
        only_with_contact=somente_contato, com_site=com_site,
        com_whatsapp=com_whatsapp, com_email=com_email,
        capital_min=capital_min, capital_max=capital_max,
        offset=offset, max_rows=limit,
    )
    try:
        session.add(AuditLog(
            actor=f"api:{auth}", action="api_v1_leads",
            detail={"uf": uf, "municipio": municipio, "cnae": cnae,
                    "limit": limit, "offset": offset, "retornados": len(leads)},
            created_at=dt.datetime.now(dt.timezone.utc)))
        session.commit()
    except Exception:
        session.rollback()
    return JSONResponse({
        "count": len(leads), "offset": offset, "limit": limit, "leads": leads,
    })
