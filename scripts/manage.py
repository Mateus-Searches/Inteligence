"""CLI operacional — rodar no servidor, sem Claude.

Exemplos:
  python -m scripts.manage import-cnpj --dir data/raw --uf GO --cnae 4520
  python -m scripts.manage run-search --name "Oficinas GO" --uf GO --cnae 4520
  python -m scripts.manage export --uf GO --cnae 4520 --min-confidence 50 --out leads.xlsx
"""
from __future__ import annotations

import argparse
from pathlib import Path

from app.db import session_scope
from app.sources.registry import seed_sources


def _paths(d: str | None, args) -> dict:
    """Monta caminhos dos arquivos RF a partir de --dir (nomes padrão) ou flags."""
    base = Path(d) if d else None
    def pick(flag, *names):
        if flag:
            return flag
        if base:
            for n in names:
                hits = sorted(base.glob(n))
                if hits:
                    return str(hits[0])
        return None
    return {
        "cnaes_path": pick(args.cnaes, "*Cnae*", "*CNAE*"),
        "municipios_path": pick(args.munic, "*Munic*", "*MUNIC*"),
        "estabelecimentos_path": pick(args.estab, "*Estabele*", "*ESTABELE*"),
        "empresas_path": pick(args.emp, "*Empresa*", "*EMPRE*"),
        "socios_path": pick(args.socios, "*Socio*", "*SOCIO*"),
        "simples_path": pick(args.simples, "*Simples*", "*SIMPLES*"),
    }


def cmd_import(args):
    from app.sources.cnpj_rf import importer as imp
    p = _paths(args.dir, args)
    flt = imp.ImportFilter(ufs=set(args.uf), cnae_prefixes=tuple(args.cnae),
                           only_active=args.only_active)
    with session_scope() as s:
        seed_sources(s)
        if p["cnaes_path"] or p["municipios_path"]:
            imp.import_reference(s, cnaes_path=p["cnaes_path"], municipios_path=p["municipios_path"])
        st = imp.import_estabelecimentos(s, p["estabelecimentos_path"], flt)
        allowed = st["basicos"]
        print("estabelecimentos:", {k: st[k] for k in ("seen", "inserted", "updated")})
        if p["empresas_path"]:
            print("empresas:", imp.import_empresas(s, p["empresas_path"], allowed))
        if p["socios_path"]:
            print("socios:", imp.import_socios(s, p["socios_path"], allowed))
        if p["simples_path"]:
            print("simples:", imp.import_simples(s, p["simples_path"], allowed))


def cmd_run_search(args):
    from app.engine.search_runner import run_search
    from app.models import Search
    from app.models.enums import SearchStatus
    with session_scope() as s:
        seed_sources(s)
        search = Search(name=args.name, status=SearchStatus.pendente,
                        params={"ufs": args.uf, "cnae_prefixes": args.cnae,
                                "only_active": True})
        s.add(search); s.flush()
        print("stats:", run_search(s, search))


def cmd_export(args):
    from app.exports.leads_export import export_leads
    with session_scope() as s:
        n = export_leads(s, args.out, fmt=args.fmt, uf=args.uf,
                         cnae_prefix=args.cnae, min_confidence=args.min_confidence,
                         only_active=True)
        print(f"{n} leads -> {args.out}")


def main():
    ap = argparse.ArgumentParser(prog="manage")
    sub = ap.add_subparsers(required=True)

    pi = sub.add_parser("import-cnpj")
    pi.add_argument("--dir"); pi.add_argument("--uf", nargs="*", default=[])
    pi.add_argument("--cnae", nargs="*", default=[])
    pi.add_argument("--only-active", action="store_true")
    for f in ("cnaes", "munic", "estab", "emp", "socios", "simples"):
        pi.add_argument(f"--{f}")
    pi.set_defaults(func=cmd_import)

    pr = sub.add_parser("run-search")
    pr.add_argument("--name", required=True); pr.add_argument("--uf", nargs="*", default=[])
    pr.add_argument("--cnae", nargs="*", default=[]); pr.set_defaults(func=cmd_run_search)

    pe = sub.add_parser("export")
    pe.add_argument("--uf"); pe.add_argument("--cnae")
    pe.add_argument("--min-confidence", type=float, default=0.0)
    pe.add_argument("--out", required=True); pe.add_argument("--fmt", default="xlsx")
    pe.set_defaults(func=cmd_export)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
