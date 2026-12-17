import datetime as dt

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.exports.leads_export import collect_rows
from app.models import Base, Company, Contact, Establishment, Score
from app.models.enums import (
    ChannelCategory, ConfidenceBand, ContactKind, SituacaoCadastral,
)


def _session():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def test_collect_rows_applies_min_confidence_and_best_contact():
    s = _session()
    comp = Company(cnpj_basico="10000001", razao_social="AUTO X LTDA")
    s.add(comp); s.flush()
    est = Establishment(cnpj="10000001000199", company_id=comp.id, nome_fantasia="AUTO X",
                        uf="GO", municipio_nome="GOIANIA", cnae_principal="4520001",
                        is_active=True, situacao=SituacaoCadastral.ativa)
    s.add(est); s.flush()
    s.add(Contact(establishment_id=est.id, kind=ContactKind.telefone,
                  value_raw="+556232110000", value_normalized="+556232110000",
                  channel_category=ChannelCategory.D, department_hint="atendimento"))
    s.add(Score(establishment_id=est.id, confidence=79, confidence_band=ConfidenceBand.moderada,
                commercial=40, is_current=True, computed_at=dt.datetime.now(dt.timezone.utc)))
    s.commit()

    assert collect_rows(s, uf="GO", min_confidence=90) == []
    rows = collect_rows(s, uf="GO", min_confidence=50)
    assert len(rows) == 1
    assert rows[0]["telefone_prioritario"] == "+556232110000"
    assert rows[0]["score_confianca"] == 79
    assert rows[0]["canal_prioritario"] == "D"
