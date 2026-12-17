"""Layout oficial dos arquivos de Dados Abertos do CNPJ (Receita Federal).

Arquivos: CSV sem cabeçalho, separador ';', aspas '"', codificação latin-1.
Publicados em https://dadosabertos.rfb.gov.br/CNPJ/ (ZIPs por tipo).
As posições abaixo seguem o metadado oficial.
"""
from __future__ import annotations

EMPRESAS = [
    "cnpj_basico", "razao_social", "natureza_juridica", "qualificacao_responsavel",
    "capital_social", "porte", "ente_federativo",
]

ESTABELECIMENTOS = [
    "cnpj_basico", "cnpj_ordem", "cnpj_dv", "identificador_matriz_filial",
    "nome_fantasia", "situacao_cadastral", "data_situacao_cadastral",
    "motivo_situacao_cadastral", "nome_cidade_exterior", "pais",
    "data_inicio_atividade", "cnae_fiscal_principal", "cnae_fiscal_secundaria",
    "tipo_logradouro", "logradouro", "numero", "complemento", "bairro", "cep",
    "uf", "municipio", "ddd_1", "telefone_1", "ddd_2", "telefone_2",
    "ddd_fax", "fax", "correio_eletronico", "situacao_especial",
    "data_situacao_especial",
]

SOCIOS = [
    "cnpj_basico", "identificador_socio", "nome_socio_razao_social",
    "cnpj_cpf_socio", "qualificacao_socio", "data_entrada_sociedade", "pais",
    "representante_legal", "nome_representante", "qualificacao_representante",
    "faixa_etaria",
]

SIMPLES = [
    "cnpj_basico", "opcao_simples", "data_opcao_simples", "data_exclusao_simples",
    "opcao_mei", "data_opcao_mei", "data_exclusao_mei",
]

# Referências (code;description)
CNAES = ["code", "description"]
NATUREZAS = ["code", "description"]
MUNICIPIOS = ["code", "description"]
QUALIFICACOES = ["code", "description"]
MOTIVOS = ["code", "description"]
PAISES = ["code", "description"]

IDENT_MATRIZ_FILIAL = {"1": "matriz", "2": "filial"}
IDENT_SOCIO = {"1": "pessoa_juridica", "2": "pessoa_fisica", "3": "estrangeiro"}
