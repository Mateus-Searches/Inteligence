"""Normalização determinística de texto, telefone, e-mail, CEP e CNPJ.

Sem IA. Tudo baseado em regras, para rodar no servidor sem dependências externas.
"""
from __future__ import annotations

import re
import unicodedata

# Sufixos societários que atrapalham a comparação de nomes
_LEGAL_SUFFIXES = [
    "ltda", "epp", "me", "eireli", "s/a", "sa", "s a", "mei",
    "comercio", "industria", "servicos", "e cia", "cia",
]
_LEGAL_RE = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in _LEGAL_SUFFIXES) + r")\b", re.IGNORECASE
)
_NONALNUM = re.compile(r"[^a-z0-9]+")
_DIGITS = re.compile(r"\d+")


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def norm_text(text: str | None) -> str:
    """minúsculo, sem acento, sem pontuação, espaços colapsados."""
    if not text:
        return ""
    t = strip_accents(text).lower()
    t = _NONALNUM.sub(" ", t)
    return " ".join(t.split())


def norm_company_name(name: str | None) -> str:
    """Como norm_text, removendo sufixos societários para comparação."""
    base = norm_text(name)
    base = _LEGAL_RE.sub(" ", base)
    return " ".join(base.split())


def only_digits(value: str | None) -> str:
    return "".join(_DIGITS.findall(value or ""))


# ---------- Telefone (Brasil) ----------
def normalize_phone_br(raw: str | None, default_ddd: str | None = None) -> dict | None:
    """Retorna dict {e164, ddd, subscriber, line_type, valid} ou None.

    line_type: 'movel' (celular, 9 dígitos iniciando em 9), 'fixo' (8 dígitos),
    'outro' (0800 etc.). Divergência de DDD NÃO invalida (Seção 7).
    """
    digits = only_digits(raw)
    if not digits:
        return None
    # remove prefixo internacional 55
    if digits.startswith("55") and len(digits) >= 12:
        digits = digits[2:]
    # 0800 / 0300 / 4003 etc.
    if digits.startswith(("0800", "0300", "4003", "4004", "4020")):
        return {"e164": None, "ddd": None, "subscriber": digits,
                "line_type": "outro", "valid": True}
    # injeta DDD padrão se vier só o assinante
    if len(digits) in (8, 9) and default_ddd:
        digits = only_digits(default_ddd) + digits
    if len(digits) == 11:
        ddd, sub = digits[:2], digits[2:]
        line = "movel" if sub.startswith("9") else "fixo"
    elif len(digits) == 10:
        ddd, sub = digits[:2], digits[2:]
        line = "fixo"
    else:
        return {"e164": None, "ddd": None, "subscriber": digits,
                "line_type": "outro", "valid": False}
    valid_ddd = 11 <= int(ddd) <= 99
    return {
        "e164": f"+55{ddd}{sub}" if valid_ddd else None,
        "ddd": ddd, "subscriber": sub, "line_type": line, "valid": valid_ddd,
    }


# ---------- E-mail ----------
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_GENERIC_LOCALPARTS = {
    "contato", "comercial", "vendas", "sac", "atendimento", "faleconosco",
    "financeiro", "adm", "administrativo", "diretoria", "gerencia",
}


def normalize_email(raw: str | None) -> dict | None:
    if not raw:
        return None
    value = raw.strip().lower()
    valid = bool(_EMAIL_RE.match(value))
    local, _, domain = value.partition("@")
    return {
        "value": value,
        "domain": domain or None,
        "syntactic_valid": valid,
        "generic": local in _GENERIC_LOCALPARTS,
    }


def norm_cep(raw: str | None) -> str | None:
    d = only_digits(raw)
    return d.zfill(8)[:8] if d else None


# ---------- CNPJ ----------
def cnpj_is_valid(cnpj: str | None) -> bool:
    d = only_digits(cnpj)
    if len(d) != 14 or len(set(d)) == 1:
        return False

    def dv(nums: str, weights: list[int]) -> int:
        s = sum(int(n) * w for n, w in zip(nums, weights))
        r = s % 11
        return 0 if r < 2 else 11 - r

    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    w2 = [6] + w1
    return dv(d[:12], w1) == int(d[12]) and dv(d[:13], w2) == int(d[13])


def format_cnpj(cnpj: str) -> str:
    d = only_digits(cnpj).zfill(14)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
