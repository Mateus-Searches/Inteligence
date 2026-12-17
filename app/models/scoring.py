"""Scores de confiança e de potencial comercial (explicáveis)."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import ConfidenceBand


class Score(Base):
    __tablename__ = "scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishments.id"), index=True)

    confidence: Mapped[float | None] = mapped_column(Float)          # 0..100
    confidence_band: Mapped[ConfidenceBand | None] = mapped_column()
    confidence_breakdown: Mapped[dict | None] = mapped_column(JSON)  # por que recebeu a pontuação

    commercial: Mapped[float | None] = mapped_column(Float)          # 0..100
    commercial_breakdown: Mapped[dict | None] = mapped_column(JSON)

    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    computed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
