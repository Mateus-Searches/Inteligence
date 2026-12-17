"""Leitura de leads qualificados (empresas + melhor contato + scores)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Contact, Establishment, Score

router = APIRouter()


class LeadOut(BaseModel):
    cnpj: str
    nome_fantasia: str | None
    razao_social: str | None
    municipio: str | None
    uf: str | None
    cnae: str | None
    confidence: float | None
    confidence_band: str | None
    commercial: float | None
    melhor_canal: str | None


@router.get("", response_model=list[LeadOut])
def list_leads(
    uf: str | None = Query(None),
    cnae_prefix: str | None = Query(None),
    min_confidence: float = Query(0),
    only_active: bool = Query(True),
    limit: int = Query(100, le=1000),
    session: Session = Depends(get_session),
) -> list[LeadOut]:
    q = (
        select(Establishment, Score)
        .join(Score, (Score.establishment_id == Establishment.id) & (Score.is_current.is_(True)))
    )
    if uf:
        q = q.where(Establishment.uf == uf.upper())
    if cnae_prefix:
        q = q.where(Establishment.cnae_principal.like(f"{cnae_prefix}%"))
    if only_active:
        q = q.where(Establishment.is_active.is_(True))
    q = q.where(Score.confidence >= min_confidence)
    q = q.order_by(Score.confidence.desc()).limit(limit)

    out: list[LeadOut] = []
    for est, sc in session.execute(q).all():
        best = session.scalar(
            select(Contact).where(Contact.establishment_id == est.id,
                                  Contact.is_suppressed.is_(False))
            .order_by(Contact.channel_category.asc()).limit(1)
        )
        out.append(LeadOut(
            cnpj=est.cnpj, nome_fantasia=est.nome_fantasia,
            razao_social=est.company.razao_social if est.company else None,
            municipio=est.municipio_nome, uf=est.uf, cnae=est.cnae_principal,
            confidence=sc.confidence,
            confidence_band=sc.confidence_band.value if sc.confidence_band else None,
            commercial=sc.commercial,
            melhor_canal=(best.channel_category.value if best and best.channel_category else None),
        ))
    return out
