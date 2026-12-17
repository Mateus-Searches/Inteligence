"""Piloto pela via de produção: run_search (com crawler offline injetado) + export.

Demonstra o caminho real (tarefa run_search -> enriquecimento -> score -> export),
sem acessar a internet: o crawler recebe um fetcher que serve sites de amostra.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.db import session_scope
from app.engine.search_runner import run_search
from app.exports.leads_export import export_leads
from app.models import Base, Score, Search, Segment, SegmentCnae, Establishment
from app.models.enums import SearchStatus
from app.db import engine
from app.sources.cnpj_rf import importer as imp
from app.sources.registry import seed_sources
from app.sources.website.crawler import Crawler

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"
OUT = Path(__file__).resolve().parent.parent / "data"

SITES = {
    "https://centrooeste.com.br/": '<a href="/contato">Contato</a>',
    "https://centrooeste.com.br/contato": (
        '<script type="application/ld+json">{"@type":"AutoRepair",'
        '"name":"Auto Centro Oeste","telephone":"(62) 3211-0000",'
        '"email":"contato@centrooeste.com.br"}</script>'
        '<p>diretoria@centrooeste.com.br — comercial@centrooeste.com.br</p>'
        '<p>(62) 3211-0000</p>'),
    "https://mecanicariov.com.br/": (
        '<p>atendimento@mecanicariov.com.br</p>'
        '<a href="https://wa.me/5564991230000">WhatsApp</a>'),
    "https://autocenterap.com.br/": (
        '<p>comercial@autocenterap.com.br (62) 3299-0000</p>'),
}


def fetcher(url: str):
    if url.endswith("/robots.txt"):
        return (200, url, "User-agent: *\nAllow: /")
    html = SITES.get(url)
    return (200, url, html) if html is not None else (404, url, "")


def setup_data(s):
    seed_sources(s)
    seg = Segment(key="oficinas_mecanicas", name="Oficinas mecânicas")
    seg.cnaes = [SegmentCnae(cnae_code="4520001"), SegmentCnae(cnae_code="4520002")]
    s.add(seg)
    imp.import_reference(s, cnaes_path=SAMPLES / "Cnaes.csv",
                         municipios_path=SAMPLES / "Municipios.csv")
    flt = imp.ImportFilter(ufs={"GO"}, cnae_prefixes=("4520",))
    st = imp.import_estabelecimentos(s, SAMPLES / "Estabelecimentos0.csv", flt)
    imp.import_empresas(s, SAMPLES / "Empresas0.csv", st["basicos"])
    imp.import_socios(s, SAMPLES / "Socios0.csv", st["basicos"])
    imp.import_simples(s, SAMPLES / "Simples0.csv", st["basicos"])


def main():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with session_scope() as s:
        setup_data(s)
        search = Search(name="Oficinas mecânicas — GO (piloto)",
                        params={"ufs": ["GO"], "cnae_prefixes": ["4520"],
                                "only_active": True, "segment_potential": 0.7},
                        status=SearchStatus.pendente)
        s.add(search); s.flush()
        stats = run_search(s, search, crawler=Crawler(fetcher=fetcher))
        print("Stats da pesquisa:", stats)

    with session_scope() as s:
        xlsx = OUT / "leads_go_oficinas.xlsx"
        n = export_leads(s, xlsx, fmt="xlsx", uf="GO", cnae_prefix="4520",
                         min_confidence=0, only_active=True)
        export_leads(s, OUT / "leads_go_oficinas.csv", fmt="csv", uf="GO",
                     cnae_prefix="4520", min_confidence=0, only_active=True)
        print(f"Exportados {n} leads para {xlsx.name} (+ .csv)")

        rows = s.execute(
            select(Establishment, Score)
            .join(Score, (Score.establishment_id == Establishment.id) &
                  (Score.is_current.is_(True)))
            .where(Establishment.is_active.is_(True))
            .order_by(Score.confidence.desc())
        ).all()
        print(f"\n{'Nome fantasia':<24}{'Município':<16}{'Conf.':>6}{'Banda':>12}{'Com.':>6}")
        for est, sc in rows:
            print(f"{(est.nome_fantasia or '')[:23]:<24}{(est.municipio_nome or '')[:15]:<16}"
                  f"{sc.confidence:>6.0f}{(sc.confidence_band.value if sc.confidence_band else ''):>12}"
                  f"{sc.commercial:>6.0f}")


if __name__ == "__main__":
    main()
