"""Extração de contatos comerciais publicados em páginas de empresas.

Processa HTML já obtido (a obtenção passa pelo guard SSRF e pelo robots.txt).
Extrai apenas dados comerciais explicitamente publicados: telefones, e-mails
institucionais, WhatsApp e dados estruturados Schema.org/JSON-LD. Não coleta
dados pessoais de indivíduos (Seção 3.2 / 3.5).
"""
from __future__ import annotations

import json
import re

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from app.engine.normalize import normalize_email, normalize_phone_br

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Telefone BR em texto livre: (62) 3000-0000 / 62 99999-9999 / +55 62 ...
_PHONE_RE = re.compile(r"(?:\+?55\s*)?(?:\(?\d{2}\)?\s*)?\d{4,5}[\-\s]?\d{4}")
_WHATS_HINT = re.compile(r"(whats|wa\.me|api\.whatsapp)", re.IGNORECASE)

# Páginas institucionais autorizadas (Seção 3.2)
RELEVANT_PATH_HINTS = (
    "contato", "fale-conosco", "faleconosco", "sobre", "quem-somos",
    "quemsomos", "empresa", "institucional", "equipe", "diretoria",
    "unidades", "atendimento",
)


def extract_jsonld(html: str) -> list[dict]:
    out: list[dict] = []
    tree = HTMLParser(html)
    for node in tree.css('script[type="application/ld+json"]'):
        txt = node.text() or ""
        try:
            data = json.loads(txt)
        except Exception:
            continue
        out.extend(data if isinstance(data, list) else [data])
    return out


def _org_from_jsonld(blocks: list[dict]) -> dict:
    org: dict = {}
    for b in blocks:
        t = b.get("@type", "")
        types = t if isinstance(t, list) else [t]
        if any(str(x).lower() in ("organization", "localbusiness", "store", "corporation")
               for x in types):
            for k in ("name", "telephone", "email", "url"):
                if b.get(k) and k not in org:
                    org[k] = b[k]
            addr = b.get("address")
            if isinstance(addr, dict):
                org.setdefault("address", addr)
    return org


def extract_contacts(html: str, default_ddd: str | None = None) -> dict:
    """Retorna candidatos de contato com proveniência mínima."""
    text = HTMLParser(html).text(separator=" ") if html else ""
    jsonld = extract_jsonld(html)
    org = _org_from_jsonld(jsonld)

    emails: dict[str, dict] = {}
    for m in set(_EMAIL_RE.findall(text)) | ({org["email"]} if org.get("email") else set()):
        ne = normalize_email(m)
        if ne and ne["syntactic_valid"]:
            emails[ne["value"]] = ne

    phones: dict[str, dict] = {}
    candidates = set(_PHONE_RE.findall(text))
    if org.get("telephone"):
        candidates.add(str(org["telephone"]))
    for raw in candidates:
        np = normalize_phone_br(raw, default_ddd=default_ddd)
        if np and np.get("valid") and np.get("e164"):
            phones[np["e164"]] = np

    whatsapp = bool(_WHATS_HINT.search(html or ""))

    return {
        "org_name": org.get("name"),
        "emails": list(emails.values()),
        "phones": list(phones.values()),
        "has_whatsapp_hint": whatsapp,
        "address": org.get("address"),
        "jsonld_found": bool(jsonld),
    }
