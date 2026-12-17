"""Score de potencial comercial para a Searches e diagnóstico de oportunidades
por produto — Seção 9.

Regra de ouro (Seção 9, linha final): distinguir AUSÊNCIA CONFIRMADA de
AUSÊNCIA DE INFORMAÇÃO. Cada sinal é tri-estado: True (confirmado presente),
False (confirmado ausente) ou None (não verificado). Nunca afirmamos que a
empresa não tem algo quando apenas não conseguimos verificar.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import Product


@dataclass
class CommercialInput:
    site_found: bool | None = None       # encontrou site?
    site_up: bool | None = None          # site no ar?
    https: bool | None = None            # HTTPS presente?
    mobile_friendly: bool | None = None  # adaptação mobile
    seo_issues: bool | None = None       # problemas técnicos de SEO detectados
    conversion_channel: bool | None = None  # canal digital de conversão (form/whatsapp)
    gbp_found: bool | None = None        # ficha Google Business Profile localizada
    recently_opened: bool | None = None  # empresa recém-aberta (fonte oficial)
    segment_potential: float = 0.5       # 0..1, potencial do segmento (calibrável)


def _lvl(present_gap: bool | None) -> str:
    """present_gap=True => oportunidade alta; False => baixa; None => indefinida."""
    if present_gap is True:
        return "alta"
    if present_gap is False:
        return "baixa"
    return "indefinida"


def score_commercial(c: CommercialInput) -> dict:
    opportunities: list[dict] = []
    notes: list[str] = []
    points = 0.0

    # --- Website ---
    if c.site_found is False:
        opportunities.append({"product": Product.website.value, "level": "alta",
                              "rationale": "Nenhum site identificado em fontes permitidas."})
        points += 30
    elif c.site_up is False:
        opportunities.append({"product": Product.website.value, "level": "alta",
                              "rationale": "Site identificado, porém fora do ar."})
        points += 25
    elif c.site_found is None:
        notes.append("Presença de site não verificada.")

    # --- SEO / posicionamento ---
    seo_gap = None
    if c.seo_issues is True or c.https is False or c.mobile_friendly is False:
        seo_gap = True
    elif c.https is True and c.mobile_friendly is True and c.seo_issues is False:
        seo_gap = False
    opportunities.append({"product": Product.seo_local.value, "level": _lvl(seo_gap),
                          "rationale": "Sinais técnicos de SEO/mobile/HTTPS."})
    if seo_gap:
        points += 20

    # --- Google Ads / posicionamento ---
    ads_gap = None
    if c.gbp_found is False or c.conversion_channel is False:
        ads_gap = True
    opportunities.append({"product": Product.google_ads.value, "level": _lvl(ads_gap),
                          "rationale": "Presença no Google e canais de conversão."})
    if ads_gap:
        points += 15

    # --- Presença digital geral ---
    if c.conversion_channel is False:
        opportunities.append({"product": Product.presenca_digital.value, "level": "alta",
                              "rationale": "Sem canal digital de conversão identificado."})
        points += 10

    # --- Sinais de momento ---
    if c.recently_opened is True:
        points += 10
        notes.append("Empresa recém-aberta: janela de aquisição.")

    # --- Potencial do segmento ---
    points += 15 * c.segment_potential

    score = max(0.0, min(100.0, points))
    return {
        "score": round(score, 1),
        "opportunities": opportunities,
        "breakdown": {"points": round(score, 1), "notes": notes,
                      "segment_potential": c.segment_potential},
    }
