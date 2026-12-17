"""Leitura em streaming dos CSVs da Receita (semicolon, latin-1), com suporte a .zip."""
from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

csv.field_size_limit(10_000_000)


def _open_text(path: str | Path) -> Iterator[io.TextIOWrapper]:
    """Abre um CSV direto ou o primeiro membro de um .zip, como texto latin-1."""
    p = Path(path)
    if p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            name = z.namelist()[0]
            with z.open(name) as raw:
                yield io.TextIOWrapper(raw, encoding="latin-1", newline="")
    else:
        with p.open("r", encoding="latin-1", newline="") as fh:
            yield fh


def iter_rows(path: str | Path, columns: list[str]) -> Iterator[dict[str, str]]:
    """Itera linhas como dict {coluna: valor}, campos vazios viram ''."""
    for fh in _open_text(path):
        reader = csv.reader(fh, delimiter=";", quotechar='"')
        for row in reader:
            if not row:
                continue
            # tolera linhas com colunas a mais/a menos
            rec = {col: (row[i].strip() if i < len(row) else "") for i, col in enumerate(columns)}
            yield rec


def parse_date(yyyymmdd: str | None) -> dt.date | None:
    if not yyyymmdd or len(yyyymmdd) != 8 or yyyymmdd == "00000000":
        return None
    try:
        return dt.datetime.strptime(yyyymmdd, "%Y%m%d").date()
    except ValueError:
        return None


def parse_decimal(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value.replace(".", "").replace(",", ".")) if "," in value else float(value)
    except ValueError:
        return None
