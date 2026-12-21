"""Exportação da lista de leads para o SDR (Seções 15/17).

Formatos: xlsx, csv e json. Layouts: padrão, Bitrix24 e Unichat. Aplica lista
de supressão e filtros (região, segmento, capital, qualidade, canais). Ordena
os mais qualificados primeiro. Não inventa registros para bater uma quantidade.
"""
from __future__ import annotations

import csv as _csv
import io
import json as _json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.commercial_intel import commercial_summary, data_quality
from app.models import Company, Contact, Domain, Establishment, Score, Suppression
from app.models.enums import ContactKind

COLUMNS = [
    "cnpj", "razao_social", "nome_fantasia", "cnae", "capital_social", "porte",
    "data_abertura", "cidade", "uf", "bairro",
    "telefone_prioritario", "telefone_alternativo", "whatsapp", "email", "site",
    "canal_prioritario", "departamento", "score_confianca", "banda_confianca",
    "score_comercial", "qualidade_cadastral", "situacao", "ultima_validacao",
    "resumo_comercial",
]

# Layouts para CRMs: lista de (cabeçalho, chave de origem em COLUMNS).
LAYOUTS = {
    "padrao": [(c, c) for c in COLUMNS],
    "bitrix": [
        ("TITLE", "razao_social"), ("NAME", "nome_fantasia"),
        ("PHONE_WORK", "telefone_prioritario"), ("PHONE_MOBILE", "whatsapp"),
        ("EMAIL_WORK", "email"), ("WEB", "site"),
        ("ADDRESS_CITY", "cidade"), ("ADDRESS_PROVINCE", "uf"),
        ("UF_CRM_CNPJ", "cnpj"), ("COMMENTS", "resumo_comercial"),
    ],
    "unichat": [
        ("nome", "nome_fantasia"), ("empresa", "razao_social"),
        ("telefone", "telefone_prioritario"), ("whatsapp", "whatsapp"),
        ("email", "email"), ("cidade", "cidade"), ("uf", "uf"),
    ],
}


def _suppressed_values(session: Session) -> set[str]:
    return set(session.scalars(select(Suppression.value_normalized)))


def _domain_info(session: Session, est_id: int) -> tuple[str, bool | None, bool | None]:
    rows = session.scalars(
        select(Domain).where(Domain.establishment_id == est_id)
        .order_by(Domain.is_canonical.desc())
    ).all()
    if not rows:
        return "", None, None
    d = rows[0]
    return d.domain, d.has_https, d.website_up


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


def collect_rows(session: Session, *, uf=None, municipio=None, cnae_prefix=None,
                 min_confidence=0.0, min_commercial=0.0, only_active=True,
                 only_with_contact=False, com_site=False, com_whatsapp=False,
                 com_email=False, capital_min=None, capital_max=None,
                 max_rows=None) -> list[dict]:
    suppressed = _suppressed_values(session)
    q = (select(Establishment, Score, Company)
         .join(Score, (Score.establishment_id == Establishment.id) & (Score.is_current.is_(True)))
         .join(Company, Company.id == Establishment.company_id))
    if uf:
        q = q.where(Establishment.uf == uf.upper())
    if municipio:
        q = q.where(Establishment.municipio_nome == municipio.upper())
    if cnae_prefix:
        q = q.where(Establishment.cnae_principal.like(f"{cnae_prefix}%"))
    if only_active:
        q = q.where(Establishment.is_active.is_(True))
    if capital_min is not None:
        q = q.where(Company.capital_social >= capital_min)
    if capital_max is not None:
        q = q.where(Company.capital_social <= capital_max)
    if com_site:
        q = q.where(select(Domain.id)
                    .where(Domain.establishment_id == Establishment.id).exists())
    if com_whatsapp:
        q = q.where(select(Contact.id).where(
            Contact.establishment_id == Establishment.id,
            Contact.kind == ContactKind.whatsapp,
            Contact.is_suppressed.is_(False)).exists())
    if com_email:
        q = q.where(select(Contact.id).where(
            Contact.establishment_id == Establishment.id,
            Contact.kind == ContactKind.email,
            Contact.is_suppressed.is_(False)).exists())
    if only_with_contact:
        q = q.where(select(Contact.id).where(
            Contact.establishment_id == Establishment.id,
            Contact.is_suppressed.is_(False)).exists())
    # Mais qualificados primeiro (confiança, depois potencial comercial).
    q = (q.where(Score.confidence >= min_confidence,
                 Score.commercial >= min_commercial)
          .order_by(Score.confidence.desc(), Score.commercial.desc()))
    if max_rows:
        q = q.limit(max_rows)

    out: list[dict] = []
    for est, sc, comp in session.execute(q).all():
        c = _best_contacts(session, est.id, suppressed)
        site, https, _up = _domain_info(session, est.id)
        has_phone = bool(c["telefone_prioritario"])
        has_whatsapp = bool(c["whatsapp"])
        has_email = bool(c["email"])
        dq, _bd = data_quality(
            est, comp, has_phone=has_phone, has_email=has_email, has_site=bool(site)
        )
        resumo = commercial_summary(
            est, comp, has_site=bool(site), https=https,
            has_phone=has_phone, has_whatsapp=has_whatsapp, has_email=has_email,
        )
        out.append({
            "cnpj": est.cnpj,
            "razao_social": comp.razao_social if comp else "",
            "nome_fantasia": est.nome_fantasia or "",
            "cnae": est.cnae_principal or "",
            "capital_social": float(comp.capital_social) if comp and comp.capital_social is not None else "",
            "porte": comp.porte or "" if comp else "",
            "data_abertura": est.data_inicio_atividade.isoformat() if est.data_inicio_atividade else "",
            "cidade": est.municipio_nome or "",
            "uf": est.uf or "", "bairro": est.bairro or "",
            **c,
            "site": site,
            "score_confianca": round(sc.confidence or 0),
            "banda_confianca": sc.confidence_band.value if sc.confidence_band else "",
            "score_comercial": round(sc.commercial or 0),
            "qualidade_cadastral": dq,
            "situacao": est.situacao.value if est.situacao else "",
            "ultima_validacao": "",
            "resumo_comercial": resumo,
        })
    return out


def _apply_layout(rows: list[dict], layout: str) -> tuple[list[str], list[dict]]:
    mapping = LAYOUTS.get(layout, LAYOUTS["padrao"])
    headers = [h for h, _ in mapping]
    mapped = [{h: r.get(src, "") for h, src in mapping} for r in rows]
    return headers, mapped


def export_leads(session: Session, path: str | Path, *, fmt: str = "xlsx", **filters) -> int:
    rows = collect_rows(session, **filters)
    headers, mapped = _apply_layout(rows, "padrao")
    path = Path(path)
    if fmt == "csv":
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=headers)
            w.writeheader()
            w.writerows(mapped)
    elif fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Leads"
        ws.append(headers)
        for r in mapped:
            ws.append([r[h] for h in headers])
        wb.save(path)
    else:
        raise ValueError(f"formato não suportado: {fmt}")
    return len(rows)


def export_bytes(session: Session, *, fmt: str = "xlsx", layout: str = "padrao",
                 **filters) -> tuple[bytes, str, int]:
    """Gera o arquivo em memória. Retorna (conteúdo, media_type, nº de linhas)."""
    rows = collect_rows(session, **filters)
    headers, mapped = _apply_layout(rows, layout)
    if fmt == "json":
        data = _json.dumps(mapped, ensure_ascii=False, indent=2).encode("utf-8")
        return data, "application/json; charset=utf-8", len(rows)
    if fmt == "csv":
        buf = io.StringIO()
        w = _csv.DictWriter(buf, fieldnames=headers)
        w.writeheader()
        w.writerows(mapped)
        return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", len(rows)
    if fmt == "xlsx":
        from openpyxl import Workbook

        wb = Workbook(write_only=True)
        ws = wb.create_sheet("Leads")
        ws.append(headers)
        for r in mapped:
            ws.append([r[h] for h in headers])
        b = io.BytesIO()
        wb.save(b)
        return (
            b.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            len(rows),
        )
    raise ValueError(f"formato não suportado: {fmt}")
