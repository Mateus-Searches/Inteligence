"""Contato empresarial — telefone/e-mail/WhatsApp com canal, validação e proveniência."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ChannelCategory, ContactKind


class Contact(Base, TimestampMixin):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    establishment_id: Mapped[int] = mapped_column(ForeignKey("establishments.id"), index=True)

    kind: Mapped[ContactKind] = mapped_column(index=True)
    value_raw: Mapped[str] = mapped_column(String(400))
    value_normalized: Mapped[str] = mapped_column(String(400), index=True)
    channel_category: Mapped[ChannelCategory | None] = mapped_column(index=True)
    department_hint: Mapped[str | None] = mapped_column(String(120))

    # Proveniência (Seção 15 — rastreabilidade)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), index=True)
    evidence_url: Mapped[str | None] = mapped_column(String(1000))
    method: Mapped[str | None] = mapped_column(String(120))
    collected_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    last_validated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))

    # Validação (Seção 7)
    syntactic_valid: Mapped[bool | None] = mapped_column(Boolean)
    domain_mx_ok: Mapped[bool | None] = mapped_column(Boolean)   # e-mail
    line_type: Mapped[str | None] = mapped_column(String(10))    # fixo/movel/outro
    shared_across_companies: Mapped[bool] = mapped_column(Boolean, default=False)
    likely_accountant: Mapped[bool] = mapped_column(Boolean, default=False)
    is_suppressed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    confidence_points: Mapped[float | None] = mapped_column(Float)

    establishment: Mapped["Establishment"] = relationship(back_populates="contacts")  # noqa: F821
