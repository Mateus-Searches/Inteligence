"""Importador dos Dados Abertos do CNPJ para o banco, com filtro região/segmento.

Ordem recomendada para um piloto regional (Fase 2):
  1. import_reference (cnaes, municípios)
  2. import_estabelecimentos(filtro UF/CNAE) -> coleta o conjunto de cnpj_basico
  3. import_empresas(restrito ao conjunto)
  4. import_socios(restrito ao conjunto)
  5. import_simples(restrito ao conjunto)

Observações de conformidade:
- O CPF do sócio já vem mascarado da Receita; guardamos só a forma mascarada.
- O telefone/e-mail da Receita é do estabelecimento e NÃO é tratado como
  contato pessoal do dono (Seção 3.1). Ele vira um Contact categoria E
  (não confirmado) apenas em etapa posterior de enriquecimento, não aqui.

Em produção, a carga da base nacional usa COPY/bulk e lotes; aqui a
implementação ORM prioriza clareza e correção e processa em lotes com flush.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Cnae, Company, Establishment, Municipality, Partner
from app.models.enums import SITUACAO_MAP, EstablishmentType, SocioType
from app.sources.cnpj_rf import layout
from app.sources.cnpj_rf.parser import iter_rows, parse_date, parse_decimal

BATCH = 5000


@dataclass
class ImportFilter:
    ufs: set[str] = field(default_factory=set)             # ex.: {"GO"}
    cnae_prefixes: tuple[str, ...] = ()                    # ex.: ("4520",) oficinas
    municipio_codes: set[str] = field(default_factory=set) # códigos RF, opcional
    only_active: bool = False

    def matches(self, rec: dict) -> bool:
        if self.ufs and rec.get("uf", "").upper() not in self.ufs:
            return False
        if self.municipio_codes and rec.get("municipio", "") not in self.municipio_codes:
            return False
        if self.cnae_prefixes:
            cnae = rec.get("cnae_fiscal_principal", "")
            if not any(cnae.startswith(p) for p in self.cnae_prefixes):
                return False
        if self.only_active and rec.get("situacao_cadastral") != "02":
            return False
        return True


def import_reference(session: Session, *, cnaes_path=None, municipios_path=None) -> dict:
    stats = {"cnaes": 0, "municipios": 0}
    if cnaes_path:
        existing = {c.code for c in session.scalars(select(Cnae.code))}
        for i, r in enumerate(iter_rows(cnaes_path, layout.CNAES)):
            if r["code"] and r["code"] not in existing:
                session.add(Cnae(code=r["code"], description=r["description"]))
                existing.add(r["code"]); stats["cnaes"] += 1
            if i % BATCH == 0:
                session.flush()
    if municipios_path:
        existing = {m.code for m in session.scalars(select(Municipality.code))}
        for i, r in enumerate(iter_rows(municipios_path, layout.MUNICIPIOS)):
            if r["code"] and r["code"] not in existing:
                session.add(Municipality(code=r["code"], name=r["description"]))
                existing.add(r["code"]); stats["municipios"] += 1
            if i % BATCH == 0:
                session.flush()
    session.flush()
    return stats


def _get_or_create_company(session: Session, cache: dict, cnpj_basico: str) -> Company:
    if cnpj_basico in cache:
        return cache[cnpj_basico]
    comp = session.scalar(select(Company).where(Company.cnpj_basico == cnpj_basico))
    if comp is None:
        comp = Company(cnpj_basico=cnpj_basico)
        session.add(comp)
        session.flush()
    cache[cnpj_basico] = comp
    return comp


def import_estabelecimentos(session: Session, path, flt: ImportFilter) -> dict:
    """Importa estabelecimentos que casam com o filtro. Retorna stats + conjunto
    de cnpj_basico encontrados (para restringir empresas/sócios/simples)."""
    cache: dict[str, Company] = {}
    basicos: set[str] = set()
    seen = inserted = updated = 0
    muni_names = {m.code: m.name for m in session.scalars(select(Municipality))}

    for rec in iter_rows(path, layout.ESTABELECIMENTOS):
        seen += 1
        if not flt.matches(rec):
            continue
        basico = rec["cnpj_basico"]
        cnpj = basico + rec["cnpj_ordem"] + rec["cnpj_dv"]
        basicos.add(basico)
        comp = _get_or_create_company(session, cache, basico)

        est = session.scalar(select(Establishment).where(Establishment.cnpj == cnpj))
        is_new = est is None
        if is_new:
            est = Establishment(cnpj=cnpj, company_id=comp.id)
            session.add(est)
        est.company_id = comp.id
        est.cnpj_ordem = rec["cnpj_ordem"]
        est.cnpj_dv = rec["cnpj_dv"]
        est.tipo = (EstablishmentType.matriz
                    if rec["identificador_matriz_filial"] == "1"
                    else EstablishmentType.filial)
        est.nome_fantasia = rec["nome_fantasia"] or None
        est.situacao = SITUACAO_MAP.get(rec["situacao_cadastral"])
        est.situacao_date = parse_date(rec["data_situacao_cadastral"])
        est.situacao_motivo = rec["motivo_situacao_cadastral"] or None
        est.data_inicio_atividade = parse_date(rec["data_inicio_atividade"])
        est.cnae_principal = rec["cnae_fiscal_principal"] or None
        est.cnae_secundarios = (
            [c for c in rec["cnae_fiscal_secundaria"].split(",") if c]
            if rec["cnae_fiscal_secundaria"] else None
        )
        est.tipo_logradouro = rec["tipo_logradouro"] or None
        est.logradouro = rec["logradouro"] or None
        est.numero = rec["numero"] or None
        est.complemento = rec["complemento"] or None
        est.bairro = rec["bairro"] or None
        est.cep = (rec["cep"] or None)
        est.uf = rec["uf"] or None
        est.municipio_code = rec["municipio"] or None
        est.municipio_nome = muni_names.get(rec["municipio"])
        est.rf_telefone1 = (rec["ddd_1"] + rec["telefone_1"]) or None if rec["telefone_1"] else None
        est.rf_telefone2 = (rec["ddd_2"] + rec["telefone_2"]) or None if rec["telefone_2"] else None
        est.rf_email = rec["correio_eletronico"] or None
        est.is_active = rec["situacao_cadastral"] == "02"

        inserted += int(is_new); updated += int(not is_new)
        if (inserted + updated) % BATCH == 0:
            session.flush()
    session.flush()
    return {"seen": seen, "inserted": inserted, "updated": updated,
            "basicos": basicos}


def import_empresas(session: Session, path, allowed: set[str] | None = None) -> dict:
    updated = 0
    for rec in iter_rows(path, layout.EMPRESAS):
        basico = rec["cnpj_basico"]
        if allowed is not None and basico not in allowed:
            continue
        comp = session.scalar(select(Company).where(Company.cnpj_basico == basico))
        if comp is None:
            continue  # sem estabelecimento no escopo; ignora
        comp.razao_social = rec["razao_social"] or None
        comp.natureza_juridica = rec["natureza_juridica"] or None
        comp.qualificacao_responsavel = rec["qualificacao_responsavel"] or None
        comp.capital_social = parse_decimal(rec["capital_social"])
        comp.porte = rec["porte"] or None
        comp.ente_federativo = rec["ente_federativo"] or None
        updated += 1
        if updated % BATCH == 0:
            session.flush()
    session.flush()
    return {"updated": updated}


def import_socios(session: Session, path, allowed: set[str] | None = None) -> dict:
    inserted = 0
    comp_cache: dict[str, int] = {}
    for rec in iter_rows(path, layout.SOCIOS):
        basico = rec["cnpj_basico"]
        if allowed is not None and basico not in allowed:
            continue
        cid = comp_cache.get(basico)
        if cid is None:
            comp = session.scalar(select(Company).where(Company.cnpj_basico == basico))
            if comp is None:
                continue
            cid = comp_cache[basico] = comp.id
        tipo = {
            "1": SocioType.pessoa_juridica, "2": SocioType.pessoa_fisica,
            "3": SocioType.estrangeiro,
        }.get(rec["identificador_socio"], SocioType.desconhecido)
        session.add(Partner(
            company_id=cid, tipo=tipo,
            nome=rec["nome_socio_razao_social"] or None,
            cpf_cnpj_mascarado=rec["cnpj_cpf_socio"] or None,  # já mascarado pela Receita
            qualificacao=rec["qualificacao_socio"] or None,
            data_entrada=parse_date(rec["data_entrada_sociedade"]),
            faixa_etaria=rec["faixa_etaria"] or None,
            representante_nome=rec["nome_representante"] or None,
            representante_qualificacao=rec["qualificacao_representante"] or None,
        ))
        inserted += 1
        if inserted % BATCH == 0:
            session.flush()
    session.flush()
    return {"inserted": inserted}


def import_simples(session: Session, path, allowed: set[str] | None = None) -> dict:
    updated = 0
    for rec in iter_rows(path, layout.SIMPLES):
        basico = rec["cnpj_basico"]
        if allowed is not None and basico not in allowed:
            continue
        comp = session.scalar(select(Company).where(Company.cnpj_basico == basico))
        if comp is None:
            continue
        comp.simples_optante = rec["opcao_simples"].upper() == "S"
        comp.mei_optante = rec["opcao_mei"].upper() == "S"
        updated += 1
    session.flush()
    return {"updated": updated}
