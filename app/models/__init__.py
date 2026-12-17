"""Agrega todos os modelos para que o metadata do SQLAlchemy os conheça."""
from app.models.base import Base, TimestampMixin
from app.models.enums import (
    ChannelCategory, ConfidenceBand, ContactKind, EstablishmentType,
    FeedbackOutcome, Product, SearchStatus, SITUACAO_MAP, SituacaoCadastral,
    SocioType, TaskStatus,
)
from app.models.reference import Cnae, LegalNature, Municipality, Segment, SegmentCnae
from app.models.company import Company, Establishment, Domain
from app.models.people import Partner
from app.models.contact import Contact
from app.models.source import Source, Evidence, FieldHistory
from app.models.scoring import Score
from app.models.commercial import Opportunity, SdrFeedback
from app.models.search import Search, Task, Worker
from app.models.ops import User, Suppression, Integration, Export, AuditLog

__all__ = [
    "Base", "TimestampMixin",
    "ChannelCategory", "ConfidenceBand", "ContactKind", "EstablishmentType",
    "FeedbackOutcome", "Product", "SearchStatus", "SITUACAO_MAP",
    "SituacaoCadastral", "SocioType", "TaskStatus",
    "Cnae", "LegalNature", "Municipality", "Segment", "SegmentCnae",
    "Company", "Establishment", "Domain", "Partner", "Contact",
    "Source", "Evidence", "FieldHistory", "Score",
    "Opportunity", "SdrFeedback", "Search", "Task", "Worker",
    "User", "Suppression", "Integration", "Export", "AuditLog",
]
