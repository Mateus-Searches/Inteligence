# Segurança e governança (Seção 19)

## Dados pessoais e LGPD
- **O fato de um dado ser público não torna seu reuso comercial irrestrito.**
  Cada fonte tem base legal e política de reuso registradas em `sources`.
- Foco em dados **empresariais**. Não coletamos perfis pessoais em massa,
  endereços residenciais, e-mails pessoais ou números particulares de indivíduos
  (Seções 3.5 e 6).
- **CPF**: a Receita publica o CPF do sócio mascarado (`***XXXXXX**`);
  guardamos apenas essa forma e nunca tentamos completá-la. Nunca armazenamos
  CPF completo, dados financeiros particulares ou dados sensíveis (Seção 19).
- **Lista de supressão** (`suppressions`): quem pediu para não ser contatado é
  respeitado em todo o pipeline e nas exportações (opt-out).
- Rastreabilidade por campo: `sources`, `evidences`, `field_history` guardam
  origem, URL/evidência, método, data de coleta e confiança.

## Vínculo societário ≠ canal de contato
O nome de um sócio no QSA **não** implica que um telefone seja dele (Seção 6). O
sistema distingue claramente o vínculo societário da identificação do canal, e
orienta o SDR sobre qual departamento/função procurar — sem inferir contatos
particulares.

## Coletor (crawler)
- Guarda **anti-SSRF** (`app/security/ssrf.py`): bloqueia loopback, redes
  privadas, link-local, reservados e o IP de metadados de nuvem
  (169.254.169.254); resolve e fixa o IP para evitar DNS rebinding.
- Respeita `robots.txt` e `crawl-delay`; limite de bytes por resposta; timeout;
  todo conteúdo da internet é tratado como **não confiável**.

## Aplicação
- Autenticação, controle de acesso por função (admin/gestor/sdr/leitura),
  segredos fora do código (`.env`, nunca versionado), logs de auditoria
  (`audit_logs`), backups e políticas de retenção.
- APIs pagas nascem **desabilitadas** e exigem autorização; há orçamento máximo
  de consultas pagas para evitar custo descontrolado.

> Este documento descreve controles de engenharia. A validação jurídica das
> bases legais por fonte e por finalidade deve ser feita pela Searches antes de
> ativar coleta em produção.
