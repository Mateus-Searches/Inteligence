"""Orquestra o cálculo e a persistência dos scores por estabelecimento."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.engine.commercial_score import CommercialInput, score_commercial
from app.engine.confidence_score import ConfidenceInput, score_contact
from app.models import Contact, Establishment, Opportunity, Score
from app.models.enums import ChannelCategory, ContactKind, Product


def _best_contact_confidence(session: Session, est: Establishment) -> dict:
    contacts = session.scalars(
        select(Contact).where(Contact.establishment_id == est.id)
    ).all()
    best = {"score": 0.0, "band": None, "breakdown": {"nota": "sem contato coletado"}}
    for c in contacts:
        # Contato colhido no site OFICIAL da própria empresa (crawler) é vínculo
        # primário; Places (method places_api) é fonte oficial de terceiro.
        own_site = (c.method == "crawler")
        if c.kind == ContactKind.email:
            tech = bool(c.domain_mx_ok) or bool(c.syntactic_valid)
        else:  # telefone/whatsapp — só guardamos valor normalizado/válido
            tech = bool(c.value_normalized)
        link = own_site or c.channel_category in (
            ChannelCategory.A, ChannelCategory.B, ChannelCategory.C)
        corrob = 1 if (est.rf_telefone1 and c.value_raw
                       and est.rf_telefone1 in c.value_raw) else 0
        ci = ConfidenceInput(
            cnpj_valid=True,  # veio da base oficial
            situacao_ativa=est.is_active,
            name_consistent=True,
            business_link_confirmed=link,
            from_official_company_source=own_site,
            independent_corroborations=corrob,
            data_age_days=0,
            tech_valid=tech,
            prior_commercial_confirmation=False,
            shared_unrelated=c.shared_across_companies,
            likely_accountant=c.likely_accountant,
            company_inactive=not est.is_active,
        )
        res = score_contact(ci)
        if res["score"] >= best["score"]:
            best = res
    return best


def score_establishment(session: Session, est: Establishment, *,
                        commercial: CommercialInput | None = None) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    conf = _best_contact_confidence(session, est)
    com = score_commercial(commercial or CommercialInput())

    # marca scores anteriores como não-correntes
    session.execute(
        update(Score).where(Score.establishment_id == est.id,
                            Score.is_current.is_(True)).values(is_current=False)
    )
    row = Score(
        establishment_id=est.id,
        confidence=conf["score"],
        confidence_band=conf["band"],
        confidence_breakdown=conf["breakdown"],
        commercial=com["score"],
        commercial_breakdown=com["breakdown"],
        is_current=True,
        computed_at=now,
    )
    session.add(row)

    # substitui oportunidades atuais
    session.query(Opportunity).filter(Opportunity.establishment_id == est.id).delete()
    for opp in com["opportunities"]:
        if opp["level"] == "indefinida":
            continue
        session.add(Opportunity(
            establishment_id=est.id, product=Product(opp["product"]),
            level=opp["level"], rationale=opp["rationale"], computed_at=now,
        ))
    session.flush()
    return {"confidence": conf["score"], "commercial": com["score"]}
