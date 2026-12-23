"""Detector de empresas possivelmente duplicadas (Seção 7) — SÓ RELATÓRIO.

Reversível e auditável: NÃO funde nada. Agrupa estabelecimentos ativos por
nome normalizado + município e, quando há CNPJs-raiz distintos no mesmo grupo,
pontua os pares com entity_resolution.compare() e lista os candidatos a revisão.

Uso (no container api):
  python -m scripts.find_duplicates --uf GO --limit 50000 --top 40
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from sqlalchemy import select

from app.db import session_scope
from app.engine.entity_resolution import EntityRecord, compare
from app.engine.normalize import norm_company_name
from app.models import Company, Establishment


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uf")
    ap.add_argument("--limit", type=int, default=50000, help="máx. estabelecimentos a varrer")
    ap.add_argument("--top", type=int, default=40, help="máx. grupos a exibir")
    a = ap.parse_args()

    with session_scope() as s:
        q = (select(Establishment.id, Establishment.cnpj, Company.cnpj_basico,
                    Company.razao_social, Establishment.nome_fantasia,
                    Establishment.municipio_nome, Establishment.uf)
             .join(Company, Company.id == Establishment.company_id)
             .where(Establishment.is_active.is_(True)))
        if a.uf:
            q = q.where(Establishment.uf == a.uf.upper())
        q = q.limit(a.limit)

        grupos: dict[tuple, list] = defaultdict(list)
        for eid, cnpj, raiz, razao, fant, mun, uf in s.execute(q):
            nome = razao or fant
            chave = (norm_company_name(nome), (mun or "").upper(), (uf or "").upper())
            if not chave[0]:
                continue
            grupos[chave].append((eid, cnpj, raiz, nome, mun, uf))

        candidatos = []
        for (nome_norm, mun, uf), itens in grupos.items():
            raizes = {it[2] for it in itens}
            if len(raizes) < 2:
                continue  # mesma empresa (matriz/filial) não é duplicata
            # pontua o primeiro par de raízes distintas
            base = itens[0]
            outro = next(it for it in itens if it[2] != base[2])
            r1 = EntityRecord(cnpj=base[1], name=base[3], municipio=mun, uf=uf)
            r2 = EntityRecord(cnpj=outro[1], name=outro[3], municipio=mun, uf=uf)
            res = compare(r1, r2)
            if res.decision in ("match", "review"):
                candidatos.append((res.score, nome_norm, mun, uf, len(raizes), res.decision))

        candidatos.sort(reverse=True)
        print(f"Grupos candidatos a duplicata (nome+município, raízes distintas): "
              f"{len(candidatos)}")
        for score, nome, mun, uf, nraiz, dec in candidatos[:a.top]:
            print(f"  [{dec:6}] score={score:.2f} raizes={nraiz:2}  {nome[:40]:40} "
                  f"{mun}/{uf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
