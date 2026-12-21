"""Inteligência comercial — Seções 9 e 10.

- data_quality: completude cadastral (0–100), explicável por um breakdown.
- commercial_summary: um resumo objetivo de POR QUE a empresa pode ser um lead
  interessante para a Searches (site, SEO, Google Ads, presença digital), sem
  inventar nada — só a partir dos dados disponíveis.
"""
from __future__ import annotations

import datetime as dt

# Pesos de completude cadastral (somam 100).
_DQ_WEIGHTS = {
    "razao_social": 10, "nome_fantasia": 8, "cnae": 10, "capital": 10,
    "porte": 6, "data_abertura": 8, "endereco": 12, "municipio_uf": 6,
    "telefone": 12, "email": 10, "site": 8,
}


def data_quality(est, company, *, has_phone: bool, has_email: bool,
                 has_site: bool) -> tuple[int, dict]:
    b: dict[str, int] = {}
    b["razao_social"] = _DQ_WEIGHTS["razao_social"] if (company and company.razao_social) else 0
    b["nome_fantasia"] = _DQ_WEIGHTS["nome_fantasia"] if est.nome_fantasia else 0
    b["cnae"] = _DQ_WEIGHTS["cnae"] if est.cnae_principal else 0
    b["capital"] = _DQ_WEIGHTS["capital"] if (company and company.capital_social) else 0
    b["porte"] = _DQ_WEIGHTS["porte"] if (company and company.porte) else 0
    b["data_abertura"] = _DQ_WEIGHTS["data_abertura"] if est.data_inicio_atividade else 0
    endereco_ok = bool(est.logradouro and est.numero and est.bairro and est.cep)
    b["endereco"] = _DQ_WEIGHTS["endereco"] if endereco_ok else 0
    b["municipio_uf"] = _DQ_WEIGHTS["municipio_uf"] if (est.municipio_nome and est.uf) else 0
    b["telefone"] = _DQ_WEIGHTS["telefone"] if (has_phone or est.rf_telefone1) else 0
    b["email"] = _DQ_WEIGHTS["email"] if (has_email or est.rf_email) else 0
    b["site"] = _DQ_WEIGHTS["site"] if has_site else 0
    return min(sum(b.values()), 100), b


def _anos_atividade(est) -> int | None:
    if not est.data_inicio_atividade:
        return None
    return max((dt.date.today() - est.data_inicio_atividade).days // 365, 0)


def commercial_summary(est, company, *, has_site: bool, https: bool | None,
                       has_phone: bool, has_whatsapp: bool, has_email: bool) -> str:
    partes: list[str] = []

    # Identidade e porte
    base = "Empresa ativa" if est.is_active else "Empresa"
    anos = _anos_atividade(est)
    if anos is not None:
        base += f" há {anos} ano(s)" if anos else ", aberta recentemente"
    if company and company.capital_social:
        try:
            val = f"{float(company.capital_social):,.0f}".replace(",", ".")
            base += f", capital de R$ {val}"
        except Exception:
            pass
    partes.append(base + ".")

    # Oportunidade digital (foco Searches)
    if not has_site:
        partes.append(
            "Não tem site identificado — oportunidade de criação de site, "
            "Google Meu Negócio e tráfego pago."
        )
    elif https is False:
        partes.append(
            "Tem site, mas sem HTTPS — oportunidade de correção técnica e SEO."
        )
    else:
        partes.append("Tem site — oportunidade de SEO, otimização e Google Ads.")

    # Canal comercial
    canais = []
    if has_whatsapp:
        canais.append("WhatsApp")
    if has_phone:
        canais.append("telefone")
    if has_email:
        canais.append("e-mail")
    if canais:
        partes.append("Contato comercial disponível: " + ", ".join(canais) + ".")
    else:
        partes.append("Sem contato comercial confirmado ainda — requer validação.")

    return " ".join(partes)
