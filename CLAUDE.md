# Notas para sessões futuras (Claude) e desenvolvedores

## Contexto
Plataforma de inteligência comercial B2B da Searches. Objetivo: listas de leads
por segmento/região com o melhor caminho até o decisor, assertivas e
rastreáveis. Deve rodar **autônoma no servidor**, sem depender do Claude nem de
IA generativa em produção (Seção 2).

## Invariantes que NÃO podem ser quebrados
- **Nunca** implementar bypass de CAPTCHA/bloqueio/autenticação. Ao encontrar,
  registrar a limitação e usar outra fonte autorizada.
- **Nunca** coletar dados pessoais de indivíduos em massa nem contatos
  particulares; foco em dados empresariais publicados. CPF só mascarado.
- Respeitar `robots.txt`, termos de uso e o guard anti-SSRF em toda coleta.
- Entity resolution é **reversível e auditável**; na dúvida, separar e revisar.
- Scores são **explicáveis** (guardar breakdown). Pesos são heurísticos a
  calibrar; não apresentar como probabilidade comprovada.
- Não apresentar funcionalidade simulada como implementada. Ver estado real no
  `ROADMAP.md`.

## Onde está cada coisa
- Modelos: `app/models/` · Conectores: `app/sources/` · Lógica: `app/engine/`
- Segurança: `app/security/` · API: `app/api/` · Workers: `app/worker/`
- Piloto ponta a ponta: `scripts/pilot_demo.py` · Amostra: `scripts/make_sample_cnpj.py`

## Comandos
```bash
pip install -r requirements.txt && pip install -e .
alembic upgrade head
pytest -q
python scripts/make_sample_cnpj.py && python scripts/pilot_demo.py
```

## Ambiente alvo
PostgreSQL 16 (+PostGIS), Redis 7, Python 3.11+. Deploy via `docker compose`.
APIs pagas ficam desabilitadas até autorização administrativa.
