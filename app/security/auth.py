"""Autenticação da aplicação (login do painel).

Sem dependências externas: hash de senha com PBKDF2 (stdlib) e sessão em cookie
assinado com HMAC usando a SECRET_KEY. Funciona de forma autônoma no servidor,
sem Claude nem serviços externos (conforme CLAUDE.md).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.models import User

COOKIE_NAME = "si_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 horas
_PBKDF2_ITERATIONS = 200_000


# --- Hash de senha (somente hash é armazenado) ---------------------------------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


# --- Sessão em cookie assinado -------------------------------------------------
def _sign(message: str) -> str:
    key = get_settings().secret_key.encode("utf-8")
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()


def make_session_token(user_id: int) -> str:
    expires = int(time.time()) + SESSION_TTL_SECONDS
    message = f"{user_id}.{expires}"
    return f"{message}.{_sign(message)}"


def read_session_token(token: str) -> int | None:
    try:
        user_id, expires, signature = token.split(".")
        message = f"{user_id}.{expires}"
        if not hmac.compare_digest(signature, _sign(message)):
            return None
        if int(expires) < int(time.time()):
            return None
        return int(user_id)
    except Exception:
        return None


# --- Link temporário de download (Seção 15) ------------------------------------
def make_download_token(filename: str, ttl_seconds: int = 86400) -> str:
    """Token assinado p/ baixar um arquivo sem login, válido por ttl (padrão 24h)."""
    import base64
    b64 = base64.urlsafe_b64encode(filename.encode("utf-8")).decode().rstrip("=")
    expires = int(time.time()) + ttl_seconds
    message = f"{b64}.{expires}"
    return f"{message}.{_sign(message)}"


def read_download_token(token: str) -> str | None:
    """Devolve o nome do arquivo se o token for válido e não expirou, senão None."""
    import base64
    try:
        b64, expires, signature = token.split(".")
        if not hmac.compare_digest(signature, _sign(f"{b64}.{expires}")):
            return None
        if int(expires) < int(time.time()):
            return None
        pad = "=" * (-len(b64) % 4)
        return base64.urlsafe_b64decode(b64 + pad).decode("utf-8")
    except Exception:
        return None


# --- Dependências FastAPI ------------------------------------------------------
def current_user(request: Request, session: Session) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    user_id = read_session_token(token)
    if not user_id:
        return None
    user = session.get(User, user_id)
    if user and user.is_active:
        return user
    return None


def require_user(
    request: Request, session: Session = Depends(get_session)
) -> User:
    user = current_user(request, session)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado"
        )
    return user


def require_role(*roles: str):
    """Dependency que exige um dos papéis dados (Seção 16). admin sempre passa."""
    allowed = set(roles) | {"admin"}

    def _dep(request: Request, session: Session = Depends(get_session)) -> User:
        user = require_user(request, session)
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Seu perfil não tem permissão para esta ação.",
            )
        return user

    return _dep
