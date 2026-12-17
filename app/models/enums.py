"""Enumerações do domínio."""
from __future__ import annotations

import enum


class EstablishmentType(str, enum.Enum):
    matriz = "matriz"
    filial = "filial"


class SituacaoCadastral(str, enum.Enum):
    nula = "nula"          # 01
    ativa = "ativa"        # 02
    suspensa = "suspensa"  # 03
    inapta = "inapta"      # 04
    baixada = "baixada"    # 08
    desconhecida = "desconhecida"


# Mapa do código numérico da Receita -> enum
SITUACAO_MAP = {
    "01": SituacaoCadastral.nula,
    "02": SituacaoCadastral.ativa,
    "03": SituacaoCadastral.suspensa,
    "04": SituacaoCadastral.inapta,
    "08": SituacaoCadastral.baixada,
}


class SocioType(str, enum.Enum):
    pessoa_juridica = "pessoa_juridica"   # 1
    pessoa_fisica = "pessoa_fisica"       # 2
    estrangeiro = "estrangeiro"           # 3
    desconhecido = "desconhecido"


class ContactKind(str, enum.Enum):
    telefone = "telefone"
    email = "email"
    whatsapp = "whatsapp"


class ChannelCategory(str, enum.Enum):
    """Seção 6 — classificação do canal até o decisor."""
    A = "A"  # canal profissional direto confirmado
    B = "B"  # administração/diretoria
    C = "C"  # whatsapp comercial oficial
    D = "D"  # atendimento comercial
    E = "E"  # contato geral/não confirmado


class ConfidenceBand(str, enum.Enum):
    muito_alta = "muito_alta"      # 90-100
    alta = "alta"                  # 80-89
    moderada = "moderada"          # 65-79
    necessita_validacao = "necessita_validacao"  # 45-64
    baixa = "baixa"                # <45


class SearchStatus(str, enum.Enum):
    pendente = "pendente"
    em_andamento = "em_andamento"
    concluida = "concluida"
    falhou = "falhou"
    cancelada = "cancelada"


class TaskStatus(str, enum.Enum):
    pendente = "pendente"
    em_andamento = "em_andamento"
    concluida = "concluida"
    falhou = "falhou"
    bloqueada = "bloqueada"  # ex.: CAPTCHA / acesso restrito registrado


class FeedbackOutcome(str, enum.Enum):
    telefone_correto = "telefone_correto"
    telefone_incorreto = "telefone_incorreto"
    empresa_inexistente = "empresa_inexistente"
    empresa_encerrada = "empresa_encerrada"
    contato_terceiros = "contato_terceiros"
    contato_comercial_confirmado = "contato_comercial_confirmado"
    contato_responsavel = "contato_responsavel"
    sem_acesso_responsavel = "sem_acesso_responsavel"
    email_invalido = "email_invalido"
    empresa_interessada = "empresa_interessada"
    empresa_sem_interesse = "empresa_sem_interesse"
    agendamento = "agendamento"
    reuniao_realizada = "reuniao_realizada"
    proposta_enviada = "proposta_enviada"
    venda_concluida = "venda_concluida"
    pedido_nao_contatar = "pedido_nao_contatar"  # vai para supressão


class Product(str, enum.Enum):
    google_ads = "google_ads"
    seo_local = "seo_local"
    posicionamento_google = "posicionamento_google"
    presenca_digital = "presenca_digital"
    website = "website"
    ecommerce = "ecommerce"
    aquisicao_clientes = "aquisicao_clientes"
    georanking = "georanking"
