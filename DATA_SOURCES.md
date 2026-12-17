# Fontes de dados

Arquitetura modular de conectores (`app/sources/`). Cada fonte declara regras de
acesso, prioridade, custo, confiabilidade, limites, política de
armazenamento/reuso e base legal (`app/sources/registry.py`). **A disponibilidade
de uma API não autoriza montar/exportar uma base permanente com todo o conteúdo.**

| Fonte | Tipo | Status | Observações |
|---|---|---|---|
| Receita Federal (Dados Abertos CNPJ) | oficial | **implementada** | Espinha dorsal. Público. |
| Site oficial da empresa | site | extrator pronto; crawler na Fase 3 | Só dados comerciais publicados; respeita robots.txt. |
| Registro.br / DNS / RDAP | domínio | planejada (Fase 5) | Validação técnica; sem prospecção sobre titular de domínio. |
| API de busca autorizada (Bing/Brave) | busca | planejada; desabilitada | Conforme contrato do provedor. |
| Econodata / Speedio / Hunter / Apollo | API licenciada | planejada; **desabilitada** | Só com autorização administrativa; validar direitos de uso. |
| Redes sociais institucionais | social | planejada | Interfaces autorizadas; sem perfis pessoais em massa. |

## Receita Federal (implementada)
- Layout oficial em `app/sources/cnpj_rf/layout.py` (empresas, estabelecimentos,
  sócios, Simples, referências). CSV `;`, latin-1, sem cabeçalho.
- Importação em lotes com filtro por UF/CNAE/município e carga incremental
  (upsert por CNPJ). Em produção, usar COPY/bulk para a base nacional.
- O telefone/e-mail da Receita pertence ao **estabelecimento**, podendo ser da
  empresa, do contador ou estar desatualizado — **não** é tratado como contato
  pessoal do dono (Seção 3.1).

## Limites e CAPTCHA
Ao encontrar CAPTCHA, autenticação obrigatória ou restrição de acesso, o sistema
**registra a limitação e usa outra fonte autorizada**. Não há e não haverá
mecanismo para contornar controles de acesso ou CAPTCHA (Seção 4).

## Corroboração
Dois diretórios que reproduzem a mesma base **não** contam como duas
confirmações independentes (Seção 3.4). A independência real das fontes é o que
soma pontos de confiança.
