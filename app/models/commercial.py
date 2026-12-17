"""Oportunidades comerciais e feedback do time de SDR."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.enums import FeedbackOutcome, Product


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishments.id"), index=True)
    product: Mapped[Product] = mapped_column(index=True)
    level: Mapped[str] = mapped_column(String(10))  # alta/moderada/baixa
    rationale: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[dict | None] = mapped_column(JSON)
    computed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))


class SdrFeedback(Base, TimestampMixin):
    __tablename__ = "sdr_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    establishment_id: Mapped[int | None] = mapped_column(ForeignKey("establishments.id"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"), index=True)
    outcome: Mapped[FeedbackOutcome] = mapped_column(index=True)
    note: Mapped[str | None] = mapped_column(Text)
    sdr_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    weight: Mapped[float | None] = mapped_column(Float)  # usado na recalibração dos scores
