"""Empresa, estabelecimento e domínio."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, JSON, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import EstablishmentType, SituacaoCadastral


class Company(Base, TimestampMixin):
    """Nível 'empresa' da Receita, chaveado pela raiz do CNPJ (8 dígitos)."""
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cnpj_basico: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    razao_social: Mapped[str | None] = mapped_column(String(400), index=True)
    natureza_juridica: Mapped[str | None] = mapped_column(String(4))
    qualificacao_responsavel: Mapped[str | None] = mapped_column(String(4))
    capital_social: Mapped[float | None] = mapped_column(Numeric(18, 2))
    porte: Mapped[str | None] = mapped_column(String(2))  # 00/01/03/05
    ente_federativo: Mapped[str | None] = mapped_column(String(200))
    # Simples Nacional / MEI
    simples_optante: Mapped[bool | None] = mapped_column(Boolean)
    mei_optante: Mapped[bool | None] = mapped_column(Boolean)

    establishments: Mapped[list["Establishment"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    partners: Mapped[list["Partner"]] = relationship(  # noqa: F821
        back_populates="company", cascade="all, delete-orphan"
    )


class Establishment(Base, TimestampMixin):
    """Nível 'estabelecimento' (CNPJ completo de 14 dígitos). Matriz ou filial."""
    __tablename__ = "establishments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    cnpj: Mapped[str] = mapped_column(String(14), unique=True, index=True)
    cnpj_ordem: Mapped[str | None] = mapped_column(String(4))
    cnpj_dv: Mapped[str | None] = mapped_column(String(2))
    tipo: Mapped[EstablishmentType | None] = mapped_column()
    nome_fantasia: Mapped[str | None] = mapped_column(String(400), index=True)

    situacao: Mapped[SituacaoCadastral | None] = mapped_column(index=True)
    situacao_date: Mapped[dt.date | None] = mapped_column(Date)
    situacao_motivo: Mapped[str | None] = mapped_column(String(4))
    data_inicio_atividade: Mapped[dt.date | None] = mapped_column(Date)

    cnae_principal: Mapped[str | None] = mapped_column(String(7), index=True)
    cnae_secundarios: Mapped[list | None] = mapped_column(JSON)

    # Endereço
    tipo_logradouro: Mapped[str | None] = mapped_column(String(60))
    logradouro: Mapped[str | None] = mapped_column(String(300))
    numero: Mapped[str | None] = mapped_column(String(30))
    complemento: Mapped[str | None] = mapped_column(String(300))
    bairro: Mapped[str | None] = mapped_column(String(200), index=True)
    cep: Mapped[str | None] = mapped_column(String(8), index=True)
    uf: Mapped[str | None] = mapped_column(String(2), index=True)
    municipio_code: Mapped[str | None] = mapped_column(String(7), index=True)
    municipio_nome: Mapped[str | None] = mapped_column(String(200), index=True)

    # Contatos originais da Receita (NÃO assumir que são do dono — ver Seção 3.1/6)
    rf_telefone1: Mapped[str | None] = mapped_column(String(20))
    rf_telefone2: Mapped[str | None] = mapped_column(String(20))
    rf_email: Mapped[str | None] = mapped_column(String(300))

    # Geo (preenchido só por fontes licenciadas; opcional)
    latitude: Mapped[float | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[float | None] = mapped_column(Numeric(10, 7))

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    company: Mapped[Company] = relationship(back_populates="establishments")
    contacts: Mapped[list["Contact"]] = relationship(  # noqa: F821
        back_populates="establishment", cascade="all, delete-orphan"
    )
    domains: Mapped[list["Domain"]] = relationship(
        back_populates="establishment", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_estab_uf_cnae", "uf", "cnae_principal"),
        Index("ix_estab_uf_mun", "uf", "municipio_nome"),
    )


class Domain(Base, TimestampMixin):
    __tablename__ = "domains"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishments.id"), index=True)
    domain: Mapped[str] = mapped_column(String(300), index=True)
    is_canonical: Mapped[bool] = mapped_column(Boolean, default=False)
    has_https: Mapped[bool | None] = mapped_column(Boolean)
    dns_ok: Mapped[bool | None] = mapped_column(Boolean)
    mx_ok: Mapped[bool | None] = mapped_column(Boolean)
    website_up: Mapped[bool | None] = mapped_column(Boolean)
    last_checked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    establishment: Mapped[Establishment] = relationship(back_populates="domains")
