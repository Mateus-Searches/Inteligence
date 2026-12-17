from app.sources.website.extractor import extract_contacts

HTML = """<html><head>
<script type="application/ld+json">
{"@type":"LocalBusiness","name":"Auto Centro Oeste",
 "telephone":"(62) 3211-0000","email":"contato@centrooeste.com.br"}
</script></head><body>
<p>Fale com a diretoria: comercial@centrooeste.com.br</p>
<a href="https://wa.me/5562991230000">WhatsApp</a>
<p>(62) 99123-0000</p>
</body></html>"""


def test_extract_contacts():
    data = extract_contacts(HTML, default_ddd="62")
    assert data["org_name"] == "Auto Centro Oeste"
    emails = {e["value"] for e in data["emails"]}
    assert "contato@centrooeste.com.br" in emails
    assert "comercial@centrooeste.com.br" in emails
    e164s = {p["e164"] for p in data["phones"]}
    assert "+556232110000" in e164s
    assert data["has_whatsapp_hint"] is True
    assert data["jsonld_found"] is True
