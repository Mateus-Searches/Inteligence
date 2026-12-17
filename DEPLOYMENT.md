# Deploy na VPS Hostinger (coexistindo com o site da Searches)

> ⚠️ A VPS **já serve o site da Searches**. Siga estes passos para não conflitar
> com ele: o Postgres/Redis ficam só em `localhost`, a API fica atrás do
> proxy/porta própria, e nada da configuração do site é alterado.

## 0. Pré-requisitos a confirmar antes de subir
- **Plano/recursos** da VPS (vCPU, RAM, disco) e **SO** (Ubuntu recomendado).
  - Piloto regional: leve (~2 vCPU / 4 GB).
  - Base **nacional** de CNPJ: reserve disco (dezenas de GB) e RAM para o import.
- Como o **site da Searches** é servido hoje (Nginx? Apache? painel?) e quais
  portas usa (normalmente 80/443). Precisamos disso para publicar a API num
  **subdomínio** sem tocar no vhost do site.
- Acesso SSH (usuário com sudo).

## 1. Docker
```bash
ssh usuario@SEU_IP
curl -fsSL https://get.docker.com | sh          # instala Docker + compose plugin
sudo usermod -aG docker $USER && newgrp docker
```

## 2. Código e ambiente
```bash
sudo mkdir -p /opt/searches-intelligence && sudo chown $USER /opt/searches-intelligence
cd /opt/searches-intelligence
# suba o repositório (git clone do repo privado OU scp do zip e unzip)
cp .env.example .env
# edite o .env: POSTGRES_PASSWORD forte, SECRET_KEY aleatório (openssl rand -hex 32)
```

## 3. Isolar o banco (não expor portas)
No `docker-compose.yml`, os serviços `db` e `redis` **não publicam portas** para
a internet (só a rede interna do compose). A `api` escuta em `8000`. Para não
colidir com o site, publique a API só em localhost:
```yaml
  api:
    ports:
      - "127.0.0.1:8000:8000"   # acessível só no servidor; o proxy expõe via subdomínio
```

## 4. Subir
```bash
docker compose up -d --build
docker compose exec api alembic upgrade head   # (o CMD já roda; isto garante)
curl -s http://127.0.0.1:8000/health            # {"status":"ok","database":true}
```

## 5. Publicar a API num subdomínio (ex.: inteligencia.searches.com.br)
Crie um **novo** server block no proxy existente (não edite o do site):
```nginx
server {
    server_name inteligencia.searches.com.br;
    location / { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }
}
```
Depois emita TLS (ex.: `certbot --nginx -d inteligencia.searches.com.br`).

## 6. Firewall
```bash
sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable
# 5432 (Postgres), 6379 (Redis) e 8000 NÃO devem ficar abertos para fora.
```

## 7. Carregar o CNPJ e rodar o piloto
```bash
mkdir -p data/raw   # baixe os ZIPs de https://dadosabertos.rfb.gov.br/CNPJ/ para cá
docker compose exec api python -m scripts.manage import-cnpj --dir data/raw --uf GO --cnae 4520
docker compose exec api python -m scripts.manage run-search --name "Oficinas GO" --uf GO --cnae 4520
docker compose exec api python -m scripts.manage export --uf GO --cnae 4520 --min-confidence 50 --out /app/data/leads_go.xlsx
docker compose cp api:/app/data/leads_go.xlsx ./leads_go.xlsx
```
O `worker` roda contínuo e consome a fila (`run_search`, `export`) de forma autônoma.

## 8. Operação 24h e reinício
`restart: unless-stopped` nos serviços já faz o stack voltar após reboot do
servidor. Agendamentos (atualização do CNPJ, novas buscas) entram na Fase 6.

## Backup
```bash
docker compose exec db pg_dump -U searches searches_intel | gzip > backup_$(date +%F).sql.gz
```

> Recomendação: fazer o **primeiro deploy junto**, confirmando os itens do passo 0
> antes de `docker compose up`, para garantir que o site da Searches não seja
> afetado.
