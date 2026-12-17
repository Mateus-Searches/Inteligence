#!/usr/bin/env bash
# Deploy da Searches Intelligence na VPS. Idempotente e seguro para coexistir
# com o site (Postgres/Redis só internos; API só em localhost). NÃO mexe no Caddy
# — a publicação no subdomínio é feita em passo separado após validar o /health.
set -euo pipefail
cd "$(dirname "$0")"

# 1) .env com segredos fortes (só gera na primeira vez)
if [ ! -f .env ]; then
  cp .env.example .env
  PW=$(openssl rand -hex 16)
  SECRET=$(openssl rand -hex 32)
  sed -i "s|trocar_senha|$PW|g; s|troque-esta-chave-em-producao|$SECRET|g" .env
  echo "POSTGRES_PASSWORD=$PW" >> .env   # usado pelo serviço db do compose
  echo "[deploy] .env criado com segredos gerados"
else
  echo "[deploy] .env já existe — mantido"
fi

# 2) API só em localhost (o Caddy do host faz o proxy público depois)
sed -i 's|^\( *\)- "8000:8000"|\1- "127.0.0.1:8000:8000"|' docker-compose.yml

# 3) Sobe o stack (build + detached). Continua no servidor mesmo se o terminal cair.
docker compose up -d --build

# 4) Migrations (o container api já roda no start; isto é reforço)
echo "[deploy] aguardando o banco subir..."
sleep 10
docker compose exec -T api alembic upgrade head || true

echo "=== STATUS ==="
docker compose ps
echo "=== HEALTH (local) ==="
sleep 3
curl -s http://127.0.0.1:8000/health || echo "(health ainda não respondeu; verifique os logs: docker compose logs api)"
echo
echo "[deploy] concluído. Próximo passo: publicar no Caddy em inteligence.searches.com.br"
