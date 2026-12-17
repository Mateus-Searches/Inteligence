"""Entity Resolution — decidir quando registros de fontes diferentes são a
mesma empresa (Seção 5).

Princípios:
- Nunca fundir de forma irreversível só por nome ou telefone parecido.
- Toda decisão é explicável (retorna os sinais e o score) e reversível
  (o chamador decide fundir ou mandar para revisão).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.engine.normalize import (
    norm_company_name, norm_cep, norm_text, only_digits, normalize_phone_br,
)

# Limiares (configuráveis / calibráveis com dados reais — Seção 11)
AUTO_MATCH = 0.90   # funde automaticamente
REVIEW_MIN = 0.55   # entre REVIEW_MIN e AUTO_MATCH -> revisão humana
# abaixo de REVIEW_MIN -> mantém separado


@dataclass
class EntityRecord:
    """Visão normalizada de um registro candidato de qualquer fonte."""
    cnpj: str | None = None
    name: str | None = None          # razão social ou nome fantasia
    municipio: str | None = None
    uf: str | None = None
    cep: str | None = None
    domain: str | None = None
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)


@dataclass
class MatchResult:
    score: float
    decision: str                    # 'match' | 'review' | 'no_match'
    signals: dict                    # por que (auditável)


def _name_sim(a: str | None, b: str | None) -> float:
    na, nb = norm_company_name(a), norm_company_name(b)
    if not na or not nb:
        return 0.0
    return fuzz.token_sort_ratio(na, nb) / 100.0


def _phone_overlap(a: list[str], b: list[str]) -> bool:
    def norm(lst):
        out = set()
        for p in lst:
            r = normalize_phone_br(p)
            if r and r.get("e164"):
                out.add(r["e164"])
        return out
    return bool(norm(a) & norm(b))


def compare(a: EntityRecord, b: EntityRecord) -> MatchResult:
    """Compara dois registros e devolve score + decisão + sinais."""
    signals: dict = {}

    # 1) CNPJ é o sinal mais forte: igualdade = match determinístico
    ca, cb = only_digits(a.cnpj), only_digits(b.cnpj)
    if ca and cb and len(ca) == 14 and len(cb) == 14:
        if ca == cb:
            return MatchResult(1.0, "match", {"cnpj": "igual"})
        # CNPJs completos diferentes: provavelmente estabelecimentos distintos.
        if ca[:8] == cb[:8]:
            signals["cnpj_raiz"] = "mesma raiz (matriz/filial da mesma empresa)"
            return MatchResult(0.80, "review", signals)
        signals["cnpj"] = "CNPJs diferentes"
        return MatchResult(0.0, "no_match", signals)

    # 2) Sem CNPJ em um dos lados: combinação probabilística de sinais
    name = _name_sim(a.name, b.name)
    signals["name_sim"] = round(name, 3)

    geo = 0.0
    if a.uf and b.uf and a.uf.upper() == b.uf.upper():
        geo += 0.5
    if a.municipio and b.municipio and norm_text(a.municipio) == norm_text(b.municipio):
        geo += 0.5
    signals["geo"] = geo

    cep_match = bool(a.cep and b.cep and norm_cep(a.cep) == norm_cep(b.cep))
    signals["cep"] = cep_match

    dom_match = bool(a.domain and b.domain
                     and a.domain.lower().lstrip("www.") == b.domain.lower().lstrip("www."))
    signals["domain"] = dom_match

    phone_match = _phone_overlap(a.phones, b.phones)
    signals["phone"] = phone_match

    # Combinação ponderada. Nome sozinho nunca basta para auto-match.
    score = (
        0.55 * name
        + 0.15 * geo
        + 0.12 * (1.0 if cep_match else 0.0)
        + 0.13 * (1.0 if dom_match else 0.0)
        + 0.05 * (1.0 if phone_match else 0.0)
    )
    # Reforço: domínio idêntico + nome razoável é quase certeza
    if dom_match and name >= 0.6:
        score = max(score, 0.92)
    # Trava: nome fraco jamais aprova sozinho
    if name < 0.5 and not dom_match:
        score = min(score, 0.5)

    if score >= AUTO_MATCH:
        decision = "match"
    elif score >= REVIEW_MIN:
        decision = "review"
    else:
        decision = "no_match"
    return MatchResult(round(score, 3), decision, signals)
