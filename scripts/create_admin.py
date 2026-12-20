"""Cria ou atualiza um usuário administrador do painel.

Uso (dentro do container):
    python -m scripts.create_admin --email ufmateus@gmail.com --name Mateus --password "<senha>"

A senha é passada como argumento (gerada no servidor); nunca é impressa aqui.
Com --reset, redefine a senha de um admin já existente.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from app.db import session_scope
from app.models import User
from app.security.auth import hash_password


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--password", required=True)
    ap.add_argument("--role", default="admin")
    ap.add_argument("--reset", action="store_true", help="redefine a senha se já existir")
    args = ap.parse_args()

    email = args.email.strip().lower()
    with session_scope() as s:
        user = s.scalar(select(User).where(User.email == email))
        if user and not args.reset:
            print(f"Usuário {email} já existe. Use --reset para redefinir a senha.")
            return 0
        if not user:
            user = User(email=email)
            s.add(user)
        user.name = args.name or user.name
        user.role = args.role
        user.is_active = True
        user.password_hash = hash_password(args.password)
    print(f"OK: admin {email} criado/atualizado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
