"""Score de confiança do contato (0–100), explicável — Seção 8.

Entrada é um dataclass simples para ser testável sem banco. A saída traz a
pontuação, a banda e o detalhamento (por que cada ponto foi dado ou tirado).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.models.enums import ConfidenceBand

# Tetos por componente (configuráveis — calibrar com resultados reais)
CAP_IDENTITY = 25
CAP_OFFICIAL = 30
CAP_INDEPENDENT = 15
CAP_FRESHNESS = 10
CAP_TECH = 10
CAP_PRIOR_COMMERCIAL = 10


@dataclass
class ConfidenceInput:
    # Identidade empresarial
    cnpj_valid: bool = False
    situacao_ativa: bool = False
    name_consistent: bool = False
    business_link_confirmed: bool = False  # o contato pertence mesmo a esta empresa?
    # Origem
    from_official_company_source: bool = False  # site/canal oficial da própria empresa
    independent_corroborations: int = 0         # nº de fontes independentes que confirmam
    data_age_days: int | None = None            # idade do dado
    # Validação técnica
    tech_valid: bool = False                    # telefone bem formado / e-mail com MX
    # Histórico comercial
    prior_commercial_confirmation: bool = False
    # Penalidades (sinais)
    contradictory: bool = False
    shared_unrelated: bool = False
    likely_accountant: bool = False
    identity_divergence: bool = False
    low_reliability_source: bool = False
    company_inactive: bool = False


def _band(score: float) -> ConfidenceBand:
    if score >= 90:
        return ConfidenceBand.muito_alta
    if score >= 80:
        return ConfidenceBand.alta
    if score >= 65:
        return ConfidenceBand.moderada
    if score >= 45:
        return ConfidenceBand.necessita_validacao
    return ConfidenceBand.baixa


def score_contact(c: ConfidenceInput) -> dict:
    bd: dict = {"componentes": {}, "penalidades": {}, "limites_aplicados": []}

    # --- Identidade (até 25) ---
    identity = 0
    if c.cnpj_valid:
        identity += 10
    if c.situacao_ativa:
        identity += 8
    if c.name_consistent:
        identity += 7
    identity = min(identity, CAP_IDENTITY)
    bd["componentes"]["identidade"] = identity

    # --- Contato em fonte oficial da empresa (até 30) ---
    official = CAP_OFFICIAL if c.from_official_company_source else 0
    bd["componentes"]["fonte_oficial"] = official

    # --- Confirmação independente (até 15) ---
    independent = min(c.independent_corroborations, 3) * 5
    independent = min(independent, CAP_INDEPENDENT)
    bd["componentes"]["confirmacao_independente"] = independent

    # --- Atualidade (até 10) ---
    if c.data_age_days is None:
        freshness = 0
    elif c.data_age_days <= 180:
        freshness = 10
    elif c.data_age_days <= 365:
        freshness = 7
    elif c.data_age_days <= 730:
        freshness = 4
    else:
        freshness = 0
    bd["componentes"]["atualidade"] = freshness

    # --- Validação técnica (até 10) ---
    tech = CAP_TECH if c.tech_valid else 0
    bd["componentes"]["validacao_tecnica"] = tech

    # --- Confirmação comercial anterior (até 10) ---
    prior = CAP_PRIOR_COMMERCIAL if c.prior_commercial_confirmation else 0
    bd["componentes"]["confirmacao_comercial"] = prior

    score = identity + official + independent + freshness + tech + prior

    # --- Penalidades ---
    pen = 0
    if c.contradictory:
        pen += 25; bd["penalidades"]["dados_contraditorios"] = -25
    if c.shared_unrelated:
        pen += 20; bd["penalidades"]["telefone_compartilhado"] = -20
    if c.likely_accountant:
        pen += 15; bd["penalidades"]["possivel_contador"] = -15
    if c.identity_divergence:
        pen += 20; bd["penalidades"]["divergencia_identidade"] = -20
    if c.low_reliability_source:
        pen += 10; bd["penalidades"]["fonte_pouco_confiavel"] = -10
    if c.company_inactive:
        pen += 25; bd["penalidades"]["empresa_inativa"] = -25
    score -= pen

    # --- Travas ---
    # Sem vínculo empresarial confirmado não pode receber confiança alta só por
    # evidências secundárias (Seção 8, parágrafo final).
    if not c.business_link_confirmed and score > 79:
        score = 79
        bd["limites_aplicados"].append("sem_vinculo_confirmado: teto 79")
    if c.company_inactive and score > 44:
        score = 44
        bd["limites_aplicados"].append("empresa_inativa: teto 44")

    score = max(0, min(100, score))
    band = _band(score)
    bd["score"] = score
    bd["banda"] = band.value
    return {"score": float(score), "band": band, "breakdown": bd}
