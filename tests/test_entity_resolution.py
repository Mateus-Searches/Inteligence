from app.engine.entity_resolution import EntityRecord, compare


def test_same_cnpj_is_match():
    a = EntityRecord(cnpj="11.222.333/0001-81", name="Empresa A")
    b = EntityRecord(cnpj="11222333000181", name="Outro nome")
    assert compare(a, b).decision == "match"


def test_same_root_different_establishment_goes_to_review():
    a = EntityRecord(cnpj="11222333000181")
    b = EntityRecord(cnpj="11222333000262")
    r = compare(a, b)
    assert r.decision == "review" and "raiz" in r.signals.get("cnpj_raiz", "")


def test_weak_name_without_domain_does_not_auto_match():
    a = EntityRecord(name="Mecanica Central", municipio="Goiania", uf="GO")
    b = EntityRecord(name="Mecanica Centro Sul", municipio="Goiania", uf="GO")
    assert compare(a, b).decision != "match"


def test_same_domain_and_decent_name_matches():
    a = EntityRecord(name="Auto Centro Oeste", domain="centrooeste.com.br")
    b = EntityRecord(name="Centro Oeste Auto Mecanica", domain="centrooeste.com.br")
    assert compare(a, b).decision == "match"
