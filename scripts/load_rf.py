"""Carga multi-parte dos Dados Abertos do CNPJ, com filtro UF/CNAE.

A base da Receita vem em várias partes por tipo (Estabelecimentos0..9.zip, etc.).
Este script processa TODAS as partes: varre todos os estabelecimentos aplicando o
filtro, coleta o conjunto de CNPJs básicos no escopo e então importa
empresas/sócios/Simples apenas desse conjunto.

Uso (dentro do container api):
  python -m scripts.load_rf --dir /app/data/raw --uf GO --cnae 4520 8630 4744
"""
from __future__ import annotations

import argparse
import glob
import os

from app.db import session_scope
from app.sources.cnpj_rf import importer as imp
from app.sources.registry import seed_sources


def find(d: str, *pats: str) -> list[str]:
    out: list[str] = []
    for p in pats:
        out += glob.glob(os.path.join(d, p))
    return sorted(set(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--uf", nargs="*", default=[])
    ap.add_argument("--cnae", nargs="*", default=[])
    ap.add_argument("--municipio", nargs="*", default=[],
                    help="códigos RF de município (opcional); restringe o recorte")
    a = ap.parse_args()
    d = a.dir
    flt = imp.ImportFilter(
        ufs={u.upper() for u in a.uf},
        cnae_prefixes=tuple(a.cnae),
        municipio_codes={m for m in a.municipio},
    )

    with session_scope() as s:
        seed_sources(s)
        cn = find(d, "*Cnae*", "*CNAE*")
        mu = find(d, "*Munic*", "*MUNIC*")
        imp.import_reference(s, cnaes_path=cn[0] if cn else None,
                             municipios_path=mu[0] if mu else None)
        print("[ref] cnaes/municipios importados", flush=True)

    basicos: set[str] = set()
    estabs = find(d, "*Estabele*", "*ESTABELE*")
    print(f"[estab] {len(estabs)} arquivo(s)", flush=True)
    for i, f in enumerate(estabs, 1):
        with session_scope() as s:
            st = imp.import_estabelecimentos(s, f, flt)
            basicos |= st["basicos"]
        print(f"[estab {i}/{len(estabs)}] {os.path.basename(f)} "
              f"lidos={st['seen']} inseridos={st['inserted']} "
              f"total_no_escopo={len(basicos)}", flush=True)

    for f in find(d, "*Empresa*", "*EMPRE*"):
        with session_scope() as s:
            r = imp.import_empresas(s, f, basicos)
        print(f"[empresa] {os.path.basename(f)} atualizadas={r['updated']}", flush=True)

    for f in find(d, "*Socio*", "*SOCIO*"):
        with session_scope() as s:
            r = imp.import_socios(s, f, basicos)
        print(f"[socio] {os.path.basename(f)} inseridos={r['inserted']}", flush=True)

    for f in find(d, "*Simples*", "*SIMPLES*"):
        with session_scope() as s:
            r = imp.import_simples(s, f, basicos)
        print(f"[simples] {os.path.basename(f)} atualizadas={r['updated']}", flush=True)

    print(f"CONCLUIDO. Empresas (CNPJ básico) no escopo: {len(basicos)}", flush=True)


if __name__ == "__main__":
    main()
