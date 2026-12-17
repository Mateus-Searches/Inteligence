"""Exportação da lista de leads para o SDR (Seção 17).

Formatos: xlsx e csv. Aplica lista de supressão e score mínimo. Colunas
conforme disponibilidade e permissões. Não inventa registros para bater uma
quantidade pedida.
"""
from __future__ import annotations

import csv as _csv
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Contact, Establishment, Score, Suppression
from app.models.enums import ChannelCategory, ContactKind

COLUMNS = [
    "cnpj", "razao_social", "nome_fantasia", "cnae", "cidade", "uf", "bairro",
    "telefone_prioritario", "telefone_alternativo", "whatsapp", "email",
    "canal_prioritario", "departamento", "score_confianca", "banda_confianca",
    "score_comercial", "situacao", "ultima_validacao",
]


def _suppressed_values(session: Session) -> set[str]:
    return set(session.scalars(select(Suppression.value_normalized)))


def _best_contacts(session: Session, est_id: int, suppressed: set[str]) -> dict:
    rows = session.scalars(
        select(Contact).where(Contact.establishment_id == est_id,
                              Contact.is_suppressed.is_(False))
        .order_by(Contact.channel_category.asc())
    ).all()
    phones = [c for c in rows if c.kind == ContactKind.telefone
              and c.value_normalized not in suppressed]
    emails = [c for c in rows if c.kind == ContactKind.email
              and c.value_normalized not in suppressed]
    whats = [c for c in rows if c.kind == ContactKind.whatsapp]
    best = rows[0] if rows else None
    return {
        "telefone_prioritario": phones[0].value_raw if phones else "",
        "telefone_alternativo": phones[1].value_raw if len(phones) > 1 else "",
        "whatsapp": whats[0].value_raw if whats else "",
        "email": emails[0].value_raw if emails else "",
        "canal_prioritario": best.channel_category.value if best and best.channel_category else "",
        "departamento": best.department_hint if best else "",
    }


def collect_rows(session: Session, *, uf=None, cnae_prefix=None,
                 min_confidence=0.0, only_active=True) -> list[dict]:
    suppressed = _suppressed_values(session)
    q = (select(Establishment, Score)
         .join(Score, (Score.establishment_id == Establishment.id) & (Score.is_current.is_(True))))
    if uf:
        q = q.where(Establishment.uf == uf.upper())
    if cnae_prefix:
        q = q.where(Establishment.cnae_principal.like(f"{cnae_prefix}%"))
    if only_active:
        q = q.where(Establishment.is_active.is_(True))
    q = q.where(Score.confidence >= min_confidence).order_by(Score.confidence.desc())

    out: list[dict] = []
    for est, sc in session.execute(q).all():
        c = _best_contacts(session, est.id, suppressed)
        out.append({
            "cnpj": est.cnpj,
            "razao_social": est.company.razao_social if est.company else "",
            "nome_fantasia": est.nome_fantasia or "",
            "cnae": est.cnae_principal or "",
            "cidade": est.municipio_nome or "",
            "uf": est.uf or "", "bairro": est.bairro or "",
            **c,
            "score_confianca": round(sc.confidence or 0),
            "banda_confianca": sc.confidence_band.value if sc.confidence_band else "",
            "score_comercial": round(sc.commercial or 0),
            "situacao": est.situacao.value if est.situacao else "",
            "ultima_validacao": "",
        })
    return out


def export_leads(session: Session, path: str | Path, *, fmt: str = "xlsx", **filters) -> int:
    rows = collect_rows(session, **filters)
    path = Path(path)
    if fmt == "csv":
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
    elif fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Leads"
        ws.append(COLUMNS)
        for r in rows:
            ws.append([r[c] for c in COLUMNS])
        wb.save(path)
    else:
        raise ValueError(f"formato não suportado: {fmt}")
    return len(rows)
