"""Gera uma amostra sintética FIEL ao layout oficial dos Dados Abertos do CNPJ,
em Goiás, para testar o pipeline ponta a ponta (sem usar dados reais).

Os CNPJs são fictícios, mas com dígitos verificadores válidos, para exercitar a
validação. Arquivos: ';' separado, aspas, latin-1, sem cabeçalho.
"""
from __future__ import annotations

import csv
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "samples"
OUT.mkdir(parents=True, exist_ok=True)


def dv(d12: str) -> str:
    def _d(nums, weights):
        s = sum(int(n) * w for n, w in zip(nums, weights))
        r = s % 11
        return "0" if r < 2 else str(11 - r)
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d13 = _d(d12, w1)
    d14 = _d(d12 + d13, [6] + w1)
    return d13 + d14


def cnpj_parts(basico: str, ordem: str = "0001"):
    return basico, ordem, dv(basico + ordem)


def w(path, rows):
    with open(path, "w", encoding="latin-1", newline="") as f:
        csv.writer(f, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL).writerows(rows)


# --- Referências ---
w(OUT / "Cnaes.csv", [
    ["4520001", "Servicos de manutencao e reparacao mecanica de veiculos automotores"],
    ["4520002", "Servicos de lanternagem ou funilaria e pintura de veiculos automotores"],
    ["8630501", "Atividade medica ambulatorial com recursos para exames complementares"],
    ["4744001", "Comercio varejista de ferragens e ferramentas"],
])
w(OUT / "Municipios.csv", [
    ["9373", "GOIANIA"], ["9607", "RIO VERDE"], ["9383", "APARECIDA DE GOIANIA"],
])

# --- Empresas (nível raiz) ---
# basico, razao, natjur, qualif, capital, porte, ente
empresas = [
    ("10000001", "AUTO MECANICA CENTRO OESTE LTDA", "2062", "49", "50000,00", "03", ""),
    ("10000002", "OFICINA DO JOAO ME", "2135", "50", "10000,00", "01", ""),
    ("10000003", "MECANICA RIO VERDE LTDA", "2062", "49", "80000,00", "03", ""),
    ("10000004", "AUTO CENTER APARECIDA LTDA", "2062", "49", "120000,00", "05", ""),
    ("10000005", "FUNILARIA E PINTURA GOIAS LTDA", "2062", "49", "30000,00", "03", ""),
    ("10000006", "OFICINA ENCERRADA LTDA", "2062", "49", "20000,00", "01", ""),
    ("10000007", "CLINICA ODONTO SORRIR LTDA", "2062", "49", "90000,00", "03", ""),
    ("10000008", "FERRAGENS CONSTRUTUDO LTDA", "2062", "49", "70000,00", "03", ""),
]
w(OUT / "Empresas0.csv", empresas)

# --- Estabelecimentos ---
# Monta 14 dígitos com DV válido. situacao: 02=ativa, 08=baixada.
def est_row(basico, fant, situ, cnae, uf, muni, ddd1="62", tel1="", email="",
            ini="20150101", ordem="0001"):
    b, o, d = cnpj_parts(basico, ordem)
    return [b, o, d, "1", fant, situ, "20200101", "", "", "", ini, cnae, "",
            "RUA", "DAS OFICINAS", "100", "", "SETOR CENTRAL", "74000000",
            uf, muni, ddd1, tel1, "", "", "", "", email, "", ""]

estabs = [
    est_row("10000001", "AUTO CENTRO OESTE", "02", "4520001", "GO", "9373", tel1="32110000", email="contato@centrooeste.com.br"),
    est_row("10000002", "OFICINA DO JOAO", "02", "4520001", "GO", "9373", tel1="991110000"),
    est_row("10000003", "MECANICA RIO VERDE", "02", "4520001", "GO", "9607", tel1="36210000", email="atendimento@mecanicariov.com.br"),
    est_row("10000004", "AUTO CENTER APARECIDA", "02", "4520001", "GO", "9383", tel1="32990000", email="comercial@autocenterap.com.br", ini="20260701"),
    est_row("10000005", "FUNILARIA GOIAS", "02", "4520002", "GO", "9373", tel1="32330000"),
    est_row("10000006", "OFICINA ENCERRADA", "08", "4520001", "GO", "9373"),
    est_row("10000007", "ODONTO SORRIR", "02", "8630501", "GO", "9373", tel1="32440000"),  # outro segmento
    est_row("10000008", "CONSTRUTUDO FERRAGENS", "02", "4744001", "SP", "0001"),           # fora da UF
]
w(OUT / "Estabelecimentos0.csv", estabs)

# --- Socios (CPF já mascarado pela Receita) ---
w(OUT / "Socios0.csv", [
    ["10000001", "2", "JOSE CARLOS PEREIRA", "***456789**", "49", "20150101", "", "", "", "", "40"],
    ["10000002", "2", "JOAO DA SILVA", "***111222**", "50", "20160101", "", "", "", "", "30"],
    ["10000003", "2", "MARIA RIBEIRO", "***333444**", "49", "20150101", "", "", "", "", "50"],
    ["10000004", "2", "ANA SOUZA", "***555666**", "49", "20240310", "", "", "", "", "30"],
])

# --- Simples / MEI ---
w(OUT / "Simples0.csv", [
    ["10000001", "S", "20150101", "", "N", "", ""],
    ["10000002", "S", "20160101", "", "S", "20160101", ""],
    ["10000003", "S", "20150101", "", "N", "", ""],
])

print(f"Amostra gerada em {OUT}")
for p in sorted(OUT.glob("*.csv")):
    print(" -", p.name)
