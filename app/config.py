"""Configuração central da plataforma.

Todas as opções vêm de variáveis de ambiente (ver .env.example), para que o
sistema rode no servidor sem edição de código e sem qualquer dependência do
Claude em produção.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Banco de dados ---
    database_url: str = Field(
        default="postgresql+psycopg://searches:searches@127.0.0.1:5432/searches_intel",
        description="DSN SQLAlchemy. Em produção use PostgreSQL; testes podem usar sqlite.",
    )
    db_echo: bool = False

    # --- Fila / cache ---
    redis_url: str = "redis://127.0.0.1:6379/0"

    # --- Coletor (motor de scraping) ---
    crawler_user_agent: str = (
        "SearchesIntelligenceBot/1.0 (+https://searches.com.br; contato@searches.com.br)"
    )
    crawler_respect_robots: bool = True
    crawler_per_domain_concurrency: int = 2
    crawler_per_domain_delay_seconds: float = 1.0
    crawler_request_timeout_seconds: float = 15.0
    crawler_max_pages_per_company: int = 12
    crawler_max_bytes_per_response: int = 3_000_000  # proteção contra conteúdo excessivo

    # --- Segurança ---
    allow_private_networks: bool = False  # guarda SSRF; nunca True em produção

    # --- Orçamento de fontes pagas (APIs B2B licenciadas) ---
    paid_sources_enabled: bool = False  # nenhuma integração paga sem autorização
    monthly_paid_lookup_budget: int = 0

    # --- Google Places API (New) — Seção 3. INERTE sem chave + autorização. ---
    google_maps_api_key: str = ""
    google_places_enabled: bool = False
    google_places_daily_budget: int = 0  # máx. consultas/dia (0 = desligado)
    google_places_unit_cost_brl: float = 0.18  # custo estimado por consulta (ajustável)

    # --- API v1 para integrações (Bitrix24, Unichat, n8n) — Seção 19 ---
    crm_api_token: str = ""  # token Bearer; vazio = API v1 só aceita login de sessão

    # --- Aplicação ---
    environment: str = "development"
    secret_key: str = "troque-esta-chave-em-producao"


@lru_cache
def get_settings() -> Settings:
    return Settings()
