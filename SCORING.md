# Scoring

Dois scores independentes e **explicáveis**. Os pesos são heurísticos iniciais
e devem ser calibrados com os resultados reais do SDR (Seção 11) — não são
probabilidades comprovadas.

## 1. Score de confiança do contato (0–100) — Seção 8
`app/engine/confidence_score.py`

| Componente | Teto |
|---|---|
| Identidade empresarial confirmada | 25 |
| Contato em fonte oficial da empresa | 30 |
| Confirmação por fonte independente | 15 |
| Atualidade do dado | 10 |
| Validação técnica do canal | 10 |
| Confirmação comercial legítima anterior | 10 |

Penalidades: dados contraditórios (−25), empresa inativa (−25), telefone
compartilhado sem relação (−20), divergência de identidade (−20), possível
contador (−15), fonte pouco confiável (−10).

**Travas (importantes):**
- Sem vínculo empresarial confirmado, o teto é **79** — evidência secundária
  acumulada não produz confiança alta sozinha.
- Empresa inativa limita o score a **44**.

Bandas: 90–100 muito alta · 80–89 alta · 65–79 moderada · 45–64 necessita
validação · <45 baixa.

Cada score persiste o `confidence_breakdown` (JSON) com o detalhamento de cada
ponto dado e tirado — é o "por quê" exigido pela Seção 8.

## 2. Score de potencial comercial (0–100) — Seção 9
`app/engine/commercial_score.py`

Diagnostica oportunidades por produto da Searches (site, SEO local, Google Ads,
presença digital…) a partir de sinais permitidos: site ausente/fora do ar,
ausência de HTTPS, mobile ruim, sem canal de conversão, empresa recém-aberta,
potencial do segmento.

**Regra de ouro:** cada sinal é tri-estado — presente / ausente **confirmado** /
não verificado. Nunca afirmamos que a empresa "não tem" algo quando apenas não
verificamos (Seção 9). Oportunidades com nível `indefinida` não viram registro.

## Calibração
O feedback do SDR (`sdr_feedback`) alimenta a recalibração dos pesos e da
priorização de fontes/segmentos/regiões (Fase 7). Modelos locais só entram
quando houver volume e qualidade suficientes; versionados, com rollback.
