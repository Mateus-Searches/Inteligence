"""Validação de contatos (Seção 8) — sintaxe + MX de e-mail e compartilhados.

Incremental e seguro: não envia nada, só consulta DNS. Rodar por agendamento.
Uso: python -m scripts.validate_contacts [--limit N] [--min-compartilhado K]
"""
from __future__ import annotations

import argparse
import time

from app.db import session_scope
from app.engine.contact_validation import detect_shared_contacts, validate_email_contacts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=3000, help="máx. e-mails a validar por execução")
    ap.add_argument("--min-compartilhado", type=int, default=5,
                    help="nº de empresas distintas p/ marcar contato como compartilhado")
    args = ap.parse_args()

    t = time.time()
    with session_scope() as s:
        n_email = validate_email_contacts(s, limit=args.limit)
    with session_scope() as s:
        n_shared = detect_shared_contacts(s, min_companies=args.min_compartilhado)
    print(f"OK validação — emails_validados={n_email} compartilhados_marcados={n_shared} "
          f"em {round(time.time()-t,1)}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
