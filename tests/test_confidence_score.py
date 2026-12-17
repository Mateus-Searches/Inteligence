from app.engine.confidence_score import ConfidenceInput, score_contact
from app.models.enums import ConfidenceBand


def test_no_business_link_capped_at_79():
    r = score_contact(ConfidenceInput(
        cnpj_valid=True, situacao_ativa=True, name_consistent=True,
        business_link_confirmed=False, from_official_company_source=True,
        independent_corroborations=2, data_age_days=10, tech_valid=True,
    ))
    assert r["score"] == 79
    assert r["band"] == ConfidenceBand.moderada


def test_confirmed_link_reaches_high_band():
    r = score_contact(ConfidenceInput(
        cnpj_valid=True, situacao_ativa=True, name_consistent=True,
        business_link_confirmed=True, from_official_company_source=True,
        independent_corroborations=2, data_age_days=10, tech_valid=True,
        prior_commercial_confirmation=True,
    ))
    assert r["score"] >= 90
    assert r["band"] == ConfidenceBand.muito_alta


def test_inactive_company_capped_low():
    r = score_contact(ConfidenceInput(
        cnpj_valid=True, situacao_ativa=False, name_consistent=True,
        business_link_confirmed=True, from_official_company_source=True,
        company_inactive=True, tech_valid=True, data_age_days=1,
    ))
    assert r["score"] <= 44
