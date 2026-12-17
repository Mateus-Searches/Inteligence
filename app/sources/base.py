"""Framework modular de conectores de fontes (Seção 3).

Cada fonte declara identificação, regras de acesso, prioridade, custo,
confiabilidade, limites de requisição, política de armazenamento/reuso e base
legal. Novas fontes são adicionadas implementando SourceConnector e
registrando um SourceDescriptor — sem alterar o núcleo.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class SourceDescriptor:
    key: str
    name: str
    kind: str                     # oficial / site / diretorio / busca / api_licenciada / social / dominio
    priority: int = 100           # menor = mais prioritário
    cost_per_lookup: float = 0.0
    reliability: float = 0.5      # 0..1
    rate_limit_per_min: int | None = None
    storage_policy: str = "permitido"
    reuse_policy: str = "verificar termos"
    legal_basis: str = "interesse legítimo (prospecção B2B) — revisar por fonte"
    requires_authorization: bool = False  # ex.: APIs pagas
    enabled: bool = True
    notes: str = ""


class SourceConnector(abc.ABC):
    """Contrato mínimo de um conector de fonte."""

    descriptor: SourceDescriptor

    @abc.abstractmethod
    def discover(self, query: dict[str, Any]) -> Iterable[dict[str, Any]]:
        """Descobre registros candidatos a partir de um filtro (região/segmento/etc.)."""

    def enrich(self, record: dict[str, Any]) -> dict[str, Any]:
        """Enriquece um registro já identificado. Opcional."""
        return record

    def health_check(self) -> bool:
        """Verifica disponibilidade da fonte. Opcional."""
        return True
