"""Validação e confiabilidade de contatos (Seção 8).

- E-mail: valida sintaxe e registro MX do domínio (sem ENVIAR nada — só DNS).
- Compartilhados: marca contatos usados por muitas empresas (provável contador/
  escritório), que não devem ser tratados como contato próprio da empresa.
Idempotente e incremental (valida só o que ainda não foi validado).
"""
from __future__ import annotations

import datetime as dt
import re

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Contact, Establishment
from app.models.enums import ContactKind

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_mx_cache: dict[str, bool] = {}


def _domain_deliverable(domain: str) -> bool:
    """True se o domínio tem MX (ou ao menos um A como fallback)."""
    if domain in _mx_cache:
        return _mx_cache[domain]
    ok = False
    try:
        import dns.resolver

        try:
            ans = dns.resolver.resolve(domain, "MX", lifetime=5.0)
            ok = len(ans) > 0
        except Exception:
            ans = dns.resolver.resolve(domain, "A", lifetime=5.0)
            ok = len(ans) > 0
    except Exception:
        ok = False
    _mx_cache[domain] = ok
    return ok


def validate_email_contacts(session: Session, limit: int = 2000) -> int:
    now = dt.datetime.now(dt.timezone.utc)
    rows = session.scalars(
        select(Contact).where(
            Contact.kind == ContactKind.email,
            Contact.domain_mx_ok.is_(None),
        ).limit(limit)
    ).all()
    n = 0
    for c in rows:
        val = (c.value_normalized or "").strip().lower()
        syn = bool(EMAIL_RE.match(val))
        c.syntactic_valid = syn
        c.domain_mx_ok = _domain_deliverable(val.rsplit("@", 1)[-1]) if syn else False
        c.last_validated_at = now
        n += 1
    return n


def detect_shared_contacts(session: Session, min_companies: int = 5) -> int:
    """Marca contatos usados por >= N EMPRESAS distintas (raiz do CNPJ).

    Conta empresas (company_id), não estabelecimentos: filiais da mesma empresa
    que repetem um telefone/e-mail não contam como compartilhamento. Recomputa
    do zero a cada execução (idempotente).
    """
    vals = list(session.scalars(
        select(Contact.value_normalized)
        .join(Establishment, Establishment.id == Contact.establishment_id)
        .where(Contact.kind.in_([ContactKind.email, ContactKind.telefone]))
        .group_by(Contact.value_normalized)
        .having(func.count(func.distinct(Establishment.company_id)) >= min_companies)
    ))
    # Recomputa: limpa marcações antigas e remarca só o conjunto atual.
    session.execute(
        update(Contact)
        .where(Contact.shared_across_companies.is_(True))
        .values(shared_across_companies=False)
    )
    total = 0
    for i in range(0, len(vals), 1000):
        chunk = vals[i:i + 1000]
        res = session.execute(
            update(Contact)
            .where(Contact.value_normalized.in_(chunk))
            .values(shared_across_companies=True)
        )
        total += res.rowcount or 0
    return total
