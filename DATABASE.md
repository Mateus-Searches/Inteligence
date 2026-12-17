# Banco de dados

PostgreSQL (produção com PostGIS). Modelos em `app/models/`, migrations em
`migrations/`. 24 tabelas, agrupadas por domínio (Seção 15).

## Identificação empresarial
- `companies` — nível "empresa" (raiz do CNPJ, 8 dígitos): razão social,
  natureza jurídica, capital, porte, Simples/MEI.
- `establishments` — nível "estabelecimento" (CNPJ 14 dígitos): matriz/filial,
  nome fantasia, situação cadastral, CNAE principal/secundários, endereço,
  telefone/e-mail da Receita, geo (opcional), `is_active`.
- `domains` — domínios do estabelecimento: canônico, HTTPS, DNS/MX, site no ar.
- `partners` — QSA (sócios/administradores); CPF sempre mascarado.

## Referência
- `cnaes`, `legal_natures`, `municipalities`, `segments`, `segment_cnaes`
  (mapeia segmento comercial da Searches → CNAEs).

## Contato e proveniência
- `contacts` — telefone/e-mail/WhatsApp com **canal** (A–E), departamento,
  validação (Seção 7), proveniência (fonte, URL, método, datas) e `is_suppressed`.
- `sources` — catálogo de fontes (prioridade, custo, confiabilidade, políticas).
- `evidences` — evidência por campo/entidade (URL, método, confiança, data).
- `field_history` — histórico de alterações valor a valor (auditável).

## Classificação
- `scores` — confiança (0–100, banda, breakdown) e potencial comercial
  (breakdown), com `is_current` e histórico.
- `opportunities` — oportunidade por produto (nível + justificativa + evidência).

## Operação
- `searches`, `tasks`, `workers` — pesquisas, fila e coletores.
- `sdr_feedback` — retorno do time comercial (Seção 11), base de calibração.
- `users`, `suppressions`, `integrations`, `exports`, `audit_logs`.

## Princípios de integridade
- Não sobrescrever automaticamente um dado confiável por outro de menor
  qualidade.
- Associações de entidade são reversíveis; na dúvida, registros ficam separados
  e vão para revisão.
- Toda informação carrega origem, método, data e grau de confiança.

## Migrations
```bash
alembic upgrade head                      # aplica
alembic revision --autogenerate -m "msg"  # nova migration a partir dos modelos
```
