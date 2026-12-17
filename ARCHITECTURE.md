# Arquitetura

## Visão geral
Monólito modular em Python, pronto para separar serviços quando a operação
crescer (Seção 14). Começa em um único VPS.

```
                    ┌──────────────┐
   Dashboard /CRM ─▶│  API FastAPI │─────▶ PostgreSQL (+PostGIS)
                    └──────┬───────┘          ▲
                           │ enfileira         │ lê/grava
                           ▼                   │
                    ┌──────────────┐    ┌──────┴───────┐
   Agendador  ─────▶│  Fila (tasks │───▶│   Workers    │
   (24h, cron)      │  / Redis)    │    │ (coleta,     │
                    └──────────────┘    │  enriquec.,  │
                                        │  score)      │
                                        └──────┬───────┘
                                               ▼
                         Conectores de fonte (modulares):
                         CNPJ RF · Site · Registro.br · Busca · APIs B2B
```

## Camadas (pasta `app/`)
- `config.py` / `db.py` — configuração por ambiente e sessão SQLAlchemy.
- `models/` — modelo de dados (Seção 15), um arquivo por domínio.
- `sources/` — **framework de conectores**. `base.py` define o contrato; cada
  fonte declara prioridade, custo, confiabilidade, limites, política de
  armazenamento/reuso e base legal. Adicionar fonte = novo módulo + descriptor,
  sem tocar no núcleo.
- `engine/` — lógica determinística: normalização, entity resolution, scores.
  **Sem IA generativa.**
- `security/` — guarda anti-SSRF do coletor.
- `api/` — API REST (dashboard + integrações).
- `worker/` — consumo autônomo da fila de tarefas.

## Stack (auditada neste ambiente)
Python 3.13 · PostgreSQL 16 (+PostGIS no container) · Redis 7 · FastAPI ·
SQLAlchemy 2 · Alembic · httpx · selectolax (lexbor) · RapidFuzz · Polars/DuckDB.
Para fases seguintes: Scrapy, Playwright (páginas JS autorizadas), Celery.

## Coleta em níveis (Seção 4)
1. HTTP leve (HTML + dados estruturados).
2. Contextual (páginas institucionais relevantes).
3. Renderização (Playwright) só quando necessário e permitido.
4. Enriquecimento complementar por outras fontes autorizadas.
Com concorrência adaptativa, limite por domínio, cache, timeout, retry com
backoff, circuit breaker, checkpoints e registro de bloqueios.

## Princípios
- Independência do Claude em produção (Seção 2): toda a lógica roda no servidor.
- Determinístico e explicável: cada decisão de associação e cada ponto de score
  são auditáveis e reversíveis.
- Fail-safe de conformidade: na dúvida, mantém registros separados e sinaliza
  para revisão; não funde de forma irreversível.
