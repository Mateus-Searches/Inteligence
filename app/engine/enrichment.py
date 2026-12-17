"""Enriquecimento de um estabelecimento a partir de dados públicos + site.

Descoberta de domínio (fase atual, sem API paga): usa o domínio do e-mail
institucional publicado pela Receita, quando não for provedor genérico. Fontes
de descoberta mais amplas (busca autorizada, Maps licenciado) entram depois e
aumentam a cobertura — ver DATA_SOURCES.md.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from app.engine.channels import classify_email, classify_phone
from app.models import Contact, Domain, Establishment
from app.models.enums import ChannelCategory, ContactKind
from app.sources.website.crawler import Crawler

GENERIC_EMAIL_PROVIDERS = {
    "gmail.com", "hotmail.com", "outlook.com", "live.com", "yahoo.com",
    "yahoo.com.br", "bol.com.br", "uol.com.br", "terra.com.br", "ig.com.br",
    "globomail.com", "icloud.com",
}


def candidate_domain(est: Establishment) -> str | None:
    if not est.rf_email or "@" not in est.rf_email:
        return None
    domain = est.rf_email.split("@")[-1].strip().lower()
    if not domain or domain in GENERIC_EMAIL_PROVIDERS:
        return None
    return domain


def enrich_establishment(session: Session, est: Establishment, *,
                         crawler: Crawler, source_id: int | None) -> dict:
    """Cria Domain + Contacts e devolve um resumo para o score comercial.

    site_found: True/False/None (None = não verificado — sem domínio candidato).
    """
    domain = candidate_domain(est)
    if not domain:
        return {"site_found": None, "https": None, "conversion_channel": None,
                "note": "sem domínio público para verificar"}

    res = crawler.crawl(domain)
    now = dt.datetime.now(dt.timezone.utc)

    session.add(Domain(
        establishment_id=est.id, domain=domain, is_canonical=True,
        has_https=res.https, website_up=res.site_up, last_checked_at=now,
    ))

    emails = res.contacts.get("emails", {}) if res.contacts else {}
    phones = res.contacts.get("phones", {}) if res.contacts else {}
    has_wa = bool(res.contacts.get("has_whatsapp_hint")) if res.contacts else False

    for value, e in emails.items():
        cat, hint = classify_email(value.split("@")[0])
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.email,
            value_raw=value, value_normalized=value, channel_category=cat,
            department_hint=hint, source_id=source_id,
            evidence_url=f"https://{domain}/", method="crawler",
            collected_at=now, last_validated_at=now,
            syntactic_valid=e.get("syntactic_valid", True),
        ))
    for e164, p in phones.items():
        corroborated = bool(est.rf_telefone1 and e164.endswith(est.rf_telefone1[-8:]))
        cat, hint = classify_phone(on_contact_page=True)
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.telefone,
            value_raw=e164, value_normalized=e164, channel_category=cat,
            department_hint=hint, source_id=source_id,
            evidence_url=f"https://{domain}/", method="crawler",
            collected_at=now, last_validated_at=now,
            syntactic_valid=True, line_type=p.get("line_type"),
        ))
    if has_wa:
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.whatsapp,
            value_raw="wa.me (site)", value_normalized=f"wa:{domain}",
            channel_category=ChannelCategory.C, department_hint="whatsapp comercial",
            source_id=source_id, evidence_url=f"https://{domain}/",
            method="crawler", collected_at=now, last_validated_at=now,
            syntactic_valid=True,
        ))
    session.flush()

    conversion = bool(emails or phones or has_wa) if res.site_up else (
        False if res.site_up is False else None)
    return {"site_found": res.site_up, "https": res.https,
            "conversion_channel": conversion, "blocked": res.blocked,
            "pages": res.pages_fetched, "note": "; ".join(res.notes[:3])}
