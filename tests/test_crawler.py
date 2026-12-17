from app.sources.website.crawler import Crawler

HOME = '<html><body><a href="/contato">Contato</a><a href="/sobre">Sobre</a></body></html>'
CONTATO = ('<html><body><p>comercial@x.com.br — (62) 3211-0000</p>'
           '<a href="https://wa.me/5562999990000">WhatsApp</a></body></html>')


def make_fetcher(pages, robots="User-agent: *\nAllow: /"):
    def f(url):
        if url.endswith("/robots.txt"):
            return (200, url, robots)
        html = pages.get(url)
        return (200, url, html) if html is not None else (404, url, "")
    return f


def test_crawl_aggregates_contacts():
    pages = {"https://x.com.br/": HOME, "https://x.com.br/contato": CONTATO}
    c = Crawler(fetcher=make_fetcher(pages))
    r = c.crawl("x.com.br")
    assert r.site_up is True and r.https is True
    assert r.pages_fetched == 2  # home + /contato
    assert "comercial@x.com.br" in r.contacts["emails"]
    assert "+556232110000" in r.contacts["phones"]
    assert r.contacts["has_whatsapp_hint"] is True


def test_robots_disallow_blocks_fetch():
    pages = {"https://x.com.br/": HOME}
    c = Crawler(fetcher=make_fetcher(pages, robots="User-agent: *\nDisallow: /"))
    r = c.crawl("x.com.br")
    assert r.pages_fetched == 0


def test_circuit_breaker_after_failures():
    def f(url):
        if url.endswith("/robots.txt"):
            return (200, url, "")
        return (500, url, "")
    c = Crawler(fetcher=f, max_failures_per_host=3)
    r = c.crawl("x.com.br")
    assert r.site_up is not True
