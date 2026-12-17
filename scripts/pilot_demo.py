"""Piloto ponta a ponta sobre a amostra sintética (Goiás, oficinas mecânicas).

Fluxo: importa CNPJ (filtro UF+CNAE) -> enriquece com contatos publicados em
sites (amostra offline, via extractor) -> calcula scores -> gera o relatório do
piloto (Seção 21). Usa apenas dados sintéticos; nada real é coletado aqui.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from sqlalchemy import func, select

from app.db import engine, session_scope
from app.engine.commercial_score import CommercialInput
from app.engine.scoring_service import score_establishment
from app.models import (
    Base, Company, Contact, Establishment, Score, Segment, SegmentCnae, Source,
)
from app.models.enums import ChannelCategory, ContactKind
from app.sources.cnpj_rf import importer as imp
from app.sources.registry import seed_sources
from app.sources.website.extractor import extract_contacts

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"

# Sites de amostra (HTML offline) mapeados por raiz de CNPJ.
SITE_HTML = {
    "10000001": """<html><head>
      <script type="application/ld+json">
      {"@type":"AutoRepair","name":"Auto Mecanica Centro Oeste",
       "telephone":"(62) 3211-0000","email":"contato@centrooeste.com.br",
       "url":"https://centrooeste.com.br"}
      </script></head><body>
      <h1>Fale com a diretoria comercial</h1>
      <p>Telefone: (62) 3211-0000 — E-mail: comercial@centrooeste.com.br</p>
      </body></html>""",
    "10000003": """<html><body>
      <h1>Mecanica Rio Verde</h1>
      <a href="https://wa.me/5564991230000">Fale no WhatsApp</a>
      <p>atendimento@mecanicariov.com.br</p></body></html>""",
}


def reset_schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def seed_segment(session):
    seg = Segment(key="oficinas_mecanicas", name="Oficinas mecânicas")
    seg.cnaes = [SegmentCnae(cnae_code="4520001"), SegmentCnae(cnae_code="4520002")]
    session.add(seg)
    session.flush()


def enrich_from_site(session, est: Establishment):
    """Cria contatos a partir do site de amostra, com proveniência e canal."""
    basico = est.company.cnpj_basico
    html = SITE_HTML.get(basico)
    if not html:
        return False  # discovery tentada, site não encontrado
    data = extract_contacts(html, default_ddd=est.rf_telefone1[:2] if est.rf_telefone1 else "62")
    now = dt.datetime.now(dt.timezone.utc)
    src_id = session.scalar(select(Source.id).where(Source.key == "company_site"))

    for e in data["emails"]:
        local = e["value"].split("@")[0]
        cat = (ChannelCategory.B if local in ("diretoria", "adm")
               else ChannelCategory.D)
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.email,
            value_raw=e["value"], value_normalized=e["value"],
            channel_category=cat, department_hint=local,
            source_id=src_id, evidence_url="https://(amostra)/contato",
            method="site_extractor", collected_at=now, last_validated_at=now,
            syntactic_valid=e["syntactic_valid"], domain_mx_ok=None,
        ))
    for p in data["phones"]:
        corroborated = bool(est.rf_telefone1 and p["e164"].endswith(est.rf_telefone1[-8:]))
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.telefone,
            value_raw=p["e164"], value_normalized=p["e164"],
            channel_category=ChannelCategory.D, department_hint="atendimento",
            source_id=src_id, evidence_url="https://(amostra)/contato",
            method="site_extractor", collected_at=now, last_validated_at=now,
            syntactic_valid=True, line_type=p["line_type"],
        ))
    if data["has_whatsapp_hint"]:
        session.add(Contact(
            establishment_id=est.id, kind=ContactKind.whatsapp,
            value_raw="(amostra wa.me)", value_normalized="wa:"+basico,
            channel_category=ChannelCategory.C, department_hint="whatsapp comercial",
            source_id=src_id, evidence_url="https://(amostra)/whatsapp",
            method="site_extractor", collected_at=now, last_validated_at=now,
            syntactic_valid=True,
        ))
    session.flush()
    return True


def main():
    reset_schema()
    with session_scope() as s:
        n = seed_sources(s)
        seed_segment(s)
        print(f"Fontes semeadas: {n}")

        imp.import_reference(s, cnaes_path=SAMPLES / "Cnaes.csv",
                             municipios_path=SAMPLES / "Municipios.csv")
        flt = imp.ImportFilter(ufs={"GO"}, cnae_prefixes=("4520",))
        est_stats = imp.import_estabelecimentos(s, SAMPLES / "Estabelecimentos0.csv", flt)
        allowed = est_stats.pop("basicos")
        emp = imp.import_empresas(s, SAMPLES / "Empresas0.csv", allowed)
        soc = imp.import_socios(s, SAMPLES / "Socios0.csv", allowed)
        sim = imp.import_simples(s, SAMPLES / "Simples0.csv", allowed)
        print(f"Estabelecimentos: {est_stats}")
        print(f"Empresas atualizadas: {emp['updated']} | Sócios: {soc['inserted']} "
              f"| Simples: {sim['updated']}")

        # Enriquecimento + score
        ests = s.scalars(select(Establishment)).all()
        today = dt.date.today()
        for est in ests:
            site_found = enrich_from_site(s, est)
            recent = bool(est.data_inicio_atividade and
                          (today - est.data_inicio_atividade).days <= 540)
            ci = CommercialInput(
                site_found=site_found, site_up=site_found or None,
                https=site_found or None,
                conversion_channel=site_found or False,
                recently_opened=recent, segment_potential=0.7,
            )
            score_establishment(s, est, commercial=ci)

    # --- Relatório do piloto ---
    with session_scope() as s:
        print("\n===== RELATÓRIO DO PILOTO — Oficinas mecânicas / GO =====")
        total = s.scalar(select(func.count()).select_from(Establishment))
        ativos = s.scalar(select(func.count()).where(Establishment.is_active.is_(True)))
        com_contato = s.scalar(
            select(func.count(func.distinct(Contact.establishment_id))))
        print(f"Universo importado (GO, CNAE 4520*): {total}")
        print(f"Ativos: {ativos} | Com contato coletado: {com_contato}")

        rows = s.execute(
            select(Establishment, Score)
            .join(Score, (Score.establishment_id == Establishment.id) &
                  (Score.is_current.is_(True)))
            .where(Establishment.is_active.is_(True))
            .order_by(Score.confidence.desc())
        ).all()
        print("\nLeads priorizados:")
        print(f"{'Nome fantasia':<26}{'Município':<16}{'Conf.':>6}{'Banda':>14}"
              f"{'Com.':>6}")
        for est, sc in rows:
            print(f"{(est.nome_fantasia or '')[:25]:<26}"
                  f"{(est.municipio_nome or '')[:15]:<16}"
                  f"{sc.confidence:>6.0f}"
                  f"{(sc.confidence_band.value if sc.confidence_band else ''):>14}"
                  f"{sc.commercial:>6.0f}")

        # Exemplo de explicabilidade (Seção 8/9)
        top = rows[0] if rows else None
        if top:
            est, sc = top
            print(f"\nPor que '{est.nome_fantasia}' pontuou {sc.confidence:.0f} "
                  f"(confiança):")
            for k, v in sc.confidence_breakdown.get("componentes", {}).items():
                print(f"   + {k}: {v}")
            for k, v in sc.confidence_breakdown.get("penalidades", {}).items():
                print(f"   - {k}: {v}")


if __name__ == "__main__":
    main()
