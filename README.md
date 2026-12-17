# Searches Intelligence

Plataforma proprietária de inteligência comercial B2B da Searches: identifica,
cruza, valida, enriquece e classifica empresas brasileiras por **segmento** e
**região**, para o time de SDR chegar ao decisor com dados assertivos e
rastreáveis.

A espinha dorsal é a base oficial de **CNPJ da Receita Federal**, enriquecida
por canais comerciais publicados pelas próprias empresas e, opcionalmente, por
APIs licenciadas (Econodata, Speedio, etc.). Roda de forma **autônoma no
servidor** — a API, os workers e o agendador não dependem do Claude nem de IA
generativa para funcionar.

> **Status (este incremento):** Fase 1 (arquitetura + banco + infra) concluída e
> início da Fase 2 (importação de CNPJ) **funcionando e testado** ponta a ponta
> sobre amostra. Demais fases no `ROADMAP.md`. Nada neste repositório coleta
> dados reais da internet por conta própria ainda — o piloto roda sobre amostra
> sintética.

## O que já funciona (testado)

- Modelo de dados completo (24 tabelas, Seção 15) em PostgreSQL + migration Alembic.
- Importador dos Dados Abertos do CNPJ com **filtro por UF e CNAE** (região/segmento).
- Extração de contatos comerciais publicados (telefone/e-mail/WhatsApp, Schema.org/JSON-LD).
- **Entity resolution** auditável e reversível (RapidFuzz + regras).
- **Score de confiança** (0–100) e **score de potencial comercial**, ambos explicáveis.
- Guarda **anti-SSRF** do coletor; respeito a `robots.txt`.
- API REST (FastAPI): `/health`, `/searches`, `/leads`.
- Piloto ponta a ponta (`scripts/pilot_demo.py`) e suíte de testes (`pytest`, 19 testes).

## Como rodar

### Opção A — Docker (produção / servidor)
```bash
cp .env.example .env            # ajuste a senha do banco e o SECRET_KEY
docker compose up -d --build
# API em http://localhost:8000  (docs em /docs)
```

### Opção B — Local (desenvolvimento)
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pip install -e .
# suba um PostgreSQL e aponte DATABASE_URL no .env
alembic upgrade head
python scripts/make_sample_cnpj.py     # amostra sintética (GO)
python scripts/pilot_demo.py           # piloto ponta a ponta
pytest -q                              # testes
```

## Importar a base real de CNPJ

1. Baixe os ZIPs oficiais de https://dadosabertos.rfb.gov.br/CNPJ/ para `data/raw/`.
2. Rode o importador com o filtro desejado (ex.: GO + oficinas):
```python
from app.db import session_scope
from app.sources.cnpj_rf import importer as imp
with session_scope() as s:
    imp.import_reference(s, cnaes_path="data/raw/Cnaes.zip",
                         municipios_path="data/raw/Municipios.zip")
    flt = imp.ImportFilter(ufs={"GO"}, cnae_prefixes=("4520",))
    st = imp.import_estabelecimentos(s, "data/raw/Estabelecimentos0.zip", flt)
    imp.import_empresas(s, "data/raw/Empresas0.zip", st["basicos"])
    imp.import_socios(s,   "data/raw/Socios0.zip",   st["basicos"])
    imp.import_simples(s,  "data/raw/Simples0.zip",  st["basicos"])
```
> A base nacional é grande (dezenas de GB descompactados). Comece pelo piloto
> regional (`ROADMAP.md`, Fase 2 / Seção 21) antes de expandir.

## Conformidade (resumo)

- Respeita `robots.txt`, termos de uso e controles de acesso. **Não** contorna
  CAPTCHA/bloqueios — registra a limitação e usa outra fonte autorizada.
- Não coleta perfis pessoais em massa nem contatos particulares de indivíduos.
- CPF do sócio é guardado só na forma **mascarada** da Receita; nunca completo.
- Controles compatíveis com a LGPD, lista de supressão (opt-out) e rastreabilidade
  por campo. Detalhes em `SECURITY.md` e `DATA_SOURCES.md`.

Documentação: `ARCHITECTURE.md`, `DATABASE.md`, `DATA_SOURCES.md`, `SCORING.md`,
`SECURITY.md`, `ROADMAP.md`.
