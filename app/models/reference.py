"""Tabelas de referência: CNAE, natureza jurídica, município, segmento."""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Cnae(Base):
    __tablename__ = "cnaes"
    code: Mapped[str] = mapped_column(String(7), primary_key=True)  # ex.: 4520001
    description: Mapped[str] = mapped_column(String(400))


class LegalNature(Base):
    __tablename__ = "legal_natures"
    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    description: Mapped[str] = mapped_column(String(400))


class Municipality(Base):
    __tablename__ = "municipalities"
    # Código do município usado pela Receita (tabela própria, != IBGE)
    code: Mapped[str] = mapped_column(String(7), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    uf: Mapped[str | None] = mapped_column(String(2), index=True, nullable=True)
    ibge_code: Mapped[str | None] = mapped_column(String(7), nullable=True)


class Segment(Base, TimestampMixin):
    """Segmento comercial da Searches (agrupa um ou mais CNAEs)."""
    __tablename__ = "segments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    cnaes: Mapped[list["SegmentCnae"]] = relationship(
        back_populates="segment", cascade="all, delete-orphan"
    )


class SegmentCnae(Base):
    __tablename__ = "segment_cnaes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("segments.id"), index=True)
    cnae_code: Mapped[str] = mapped_column(String(7), index=True)
    segment: Mapped[Segment] = relationship(back_populates="cnaes")
