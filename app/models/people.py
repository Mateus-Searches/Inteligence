"""Quadro societário (QSA).

Conformidade: a Receita publica o CPF do sócio já mascarado (***XXXXXX**).
Armazenamos apenas essa forma mascarada e NUNCA tentamos completá-la
(Seção 19 — nunca armazenar CPF completo).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import SocioType


class Partner(Base, TimestampMixin):
    __tablename__ = "partners"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    tipo: Mapped[SocioType | None] = mapped_column()
    nome: Mapped[str | None] = mapped_column(String(300), index=True)
    cpf_cnpj_mascarado: Mapped[str | None] = mapped_column(String(20))  # sempre mascarado
    qualificacao: Mapped[str | None] = mapped_column(String(4))
    data_entrada: Mapped[dt.date | None] = mapped_column(Date)
    faixa_etaria: Mapped[str | None] = mapped_column(String(2))
    representante_nome: Mapped[str | None] = mapped_column(String(300))
    representante_qualificacao: Mapped[str | None] = mapped_column(String(4))

    company: Mapped["Company"] = relationship(back_populates="partners")  # noqa: F821
