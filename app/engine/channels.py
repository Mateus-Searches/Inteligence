"""Classificação do canal de contato (categorias A–E da Seção 6).

Conservador por natureza: só classifica como diretoria (B) quando o próprio
rótulo publicado indica administração/direção. Nunca infere número particular.
"""
from __future__ import annotations

from app.models.enums import ChannelCategory

_B_HINTS = {"diretoria", "diretor", "gerencia", "gerente", "adm",
            "administrativo", "socio", "proprietario", "dono"}
_D_HINTS = {"comercial", "vendas", "sdr", "negocios"}
_E_HINTS = {"contato", "sac", "atendimento", "faleconosco", "financeiro", "info"}


def classify_email(local_part: str) -> tuple[ChannelCategory, str]:
    lp = (local_part or "").lower()
    if lp in _B_HINTS:
        return ChannelCategory.B, lp
    if lp in _D_HINTS:
        return ChannelCategory.D, lp
    if lp in _E_HINTS:
        return ChannelCategory.E, lp
    return ChannelCategory.E, lp or "email"


def classify_phone(on_contact_page: bool) -> tuple[ChannelCategory, str]:
    # Telefone publicado numa página de contato = atendimento comercial (D).
    return (ChannelCategory.D, "atendimento") if on_contact_page else (ChannelCategory.E, "geral")
