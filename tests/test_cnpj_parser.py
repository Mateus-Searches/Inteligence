import datetime as dt
from pathlib import Path

from app.sources.cnpj_rf import layout
from app.sources.cnpj_rf.parser import iter_rows, parse_date, parse_decimal


def test_parse_date_and_decimal():
    assert parse_date("20150131") == dt.date(2015, 1, 31)
    assert parse_date("00000000") is None
    assert parse_decimal("50000,00") == 50000.0
    assert parse_decimal("1234") == 1234.0
    assert parse_decimal("") is None


def test_iter_rows_semicolon_latin1(tmp_path: Path):
    p = tmp_path / "Cnaes.csv"
    p.write_text('"4520001";"Manutencao de veiculos"\n"8630501";"Clinica"\n',
                 encoding="latin-1")
    rows = list(iter_rows(p, layout.CNAES))
    assert rows[0] == {"code": "4520001", "description": "Manutencao de veiculos"}
    assert len(rows) == 2
