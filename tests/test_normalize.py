from app.engine.normalize import (
    cnpj_is_valid, norm_company_name, normalize_email, normalize_phone_br,
)


def test_cnpj_valid_and_invalid():
    assert cnpj_is_valid("11.222.333/0001-81") is True
    assert cnpj_is_valid("11.222.333/0001-80") is False
    assert cnpj_is_valid("00000000000000") is False
    assert cnpj_is_valid("123") is False


def test_company_name_strips_suffixes():
    assert norm_company_name("Auto Mecânica Centro Oeste LTDA") == "auto mecanica centro oeste"
    assert norm_company_name("Oficina do João ME") == "oficina do joao"


def test_phone_mobile_and_landline():
    assert normalize_phone_br("(62) 99123-4567")["line_type"] == "movel"
    assert normalize_phone_br("62 3211-0000")["line_type"] == "fixo"
    # injeta DDD quando vem só o assinante
    assert normalize_phone_br("3211-0000", default_ddd="62")["e164"] == "+556232110000"
    # +55 é removido
    assert normalize_phone_br("+55 62 99123-4567")["e164"] == "+5562991234567"


def test_email_generic_flag():
    assert normalize_email("Comercial@Empresa.com.BR")["generic"] is True
    assert normalize_email("joao.silva@empresa.com")["generic"] is False
    assert normalize_email("sem-arroba")["syntactic_valid"] is False
