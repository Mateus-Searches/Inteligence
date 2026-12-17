# Roadmap (Seção 22)

Legenda: ✅ feito · 🟡 parcial · ⬜ pendente

| Fase | Descrição | Status |
|---|---|---|
| 1 | Auditoria do ambiente, arquitetura, banco e infraestrutura | ✅ |
| 2 | Importação da base oficial de CNPJ + filtros região/segmento | 🟡 (importador + CLI `manage import-cnpj` prontos e testados; falta rodar base nacional em lote/COPY) |
| 3 | Descoberta de fontes e crawler de sites empresariais | 🟡 (crawler em níveis + robots + guard SSRF + circuit breaker prontos e testados; falta Playwright p/ páginas JS e descoberta por busca autorizada) |
| 4 | Cruzamento, identificação, deduplicação e validação | 🟡 (entity resolution, validações e enriquecimento prontos; falta orquestração/dedup em massa) |
| 5 | Score de confiança + diagnóstico de oportunidades | ✅ núcleo (calibrar com dados reais) |
| 6 | Dashboard, agendamento, workers e exportações | 🟡 (worker consome a fila: `run_search` e `export` funcionando; exportação xlsx/csv pronta; falta dashboard Next.js e agendador) |
| 7 | Integrações com CRM (Bitrix24/Unichat/GeoRanking/n8n) e feedback | ⬜ (modelo `integrations`/`sdr_feedback` pronto) |
| 8 | Testes reais, benchmarks, segurança e otimizações | 🟡 (19 testes unitários; faltam benchmarks 1k→1M e amostra auditada) |
| 9 | Implantação autônoma em produção | ⬜ (Docker Compose pronto; falta provisionar o VPS) |
| 10 | Documentação, manutenção e expansão | 🟡 (docs principais escritas) |

## Próximo incremento sugerido
1. **Deploy do piloto na VPS** (ver `DEPLOYMENT.md`), coexistindo com o site.
2. **Fase 2 completa:** carga da base nacional via COPY/bulk + atualização
   incremental agendada. Piloto real GO (Rio Verde, Goiânia, Aparecida) nos
   segmentos da Seção 21, com o relatório de universo/ativos/contatos/scores/
   duplicidades/tempo/custo.
3. **Fase 3+:** descoberta de domínio além do e-mail da Receita (busca
   autorizada) para aumentar a cobertura; Playwright para sites que exigem JS.
4. **Fase 6:** agendador 24h + início do dashboard Next.js.

## Metas de qualidade (engenharia, a comprovar — Seção 20)
Precisão de associação ≥ 98% e de contatos "alta confiança" ≥ 95% em amostra
auditada manualmente; duplicidades < 1%; medir também **cobertura** (precisão
alta descartando tudo não serve). São metas, não resultados comprovados.
