"""URL loading, with a fake website and a fake address book: no internet needed."""

import httpx2
import pytest

from app.ingest import fetch
from app.ingest.extract import DocumentError
from app.ingest.fetch import url_to_text

PUBLIC, PRIVATE = "93.184.216.34", "10.0.0.5"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    def getaddrinfo(host, port, **_):
        address = {"site.test": PUBLIC, "files.test": PUBLIC, "inside.test": PRIVATE}
        return [(None, None, None, "", (address.get(host, host), port))]

    monkeypatch.setattr(fetch.socket, "getaddrinfo", getaddrinfo)


def load(url, *answers):
    """Opens the address; the fake website gives these answers in order."""
    waiting = list(answers)
    transport = httpx2.MockTransport(lambda request: waiting.pop(0))
    return url_to_text(url, transport)


def redirect(location):
    return httpx2.Response(307, headers={"Location": location})


def test_web_page():
    page = httpx2.Response(200, html="<title>Prices</title><body><p>22 000 UZS</p></body>")
    url = "https://site.test/prices"
    assert load(url, page) == ("Prices", "22 000 UZS", url)


@pytest.mark.parametrize("address", ["https://site.test/uz/faq", "/uz/faq"])
def test_all_languages_of_a_page_have_the_same_key(address):
    html = (
        '<link rel="alternate" hrefLang="ru" href="https://site.test/ru/faq"/>'
        f'<link rel="alternate" hrefLang="x-default" href="{address}"/><p>FAQ</p>'
    )
    for language in ("uz", "ru", "en"):
        page = load(f"https://site.test/{language}/faq", httpx2.Response(200, html=html))
        assert page.page_key == "https://site.test/uz/faq"


def test_page_without_a_usable_main_version_is_its_own_key():
    html = '<link rel="alternate" hreflang="x-default" href="http://site.test:port/"><p>FAQ</p>'
    answers = [redirect("/ru/faq#prices"), httpx2.Response(200, html=html)]
    assert load("https://site.test/faq", *answers).page_key == "https://site.test/ru/faq"


def test_follows_a_redirect_and_keeps_the_first_file_name():
    file = httpx2.Response(200, text="Narx: 22 000 so‘m")
    answers = [redirect("https://files.test/8f3a.txt"), file]
    page = load("https://site.test/tarif.txt", *answers)
    assert (page.title, page.text) == ("tarif.txt", "Narx: 22 000 so‘m")
    # Not the storage address: the next upload of the file will have another one.
    assert page.page_key == "https://site.test/tarif.txt"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8010/health",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "https://inside.test/",
    ],
)
def test_private_addresses_are_blocked(url):
    with pytest.raises(DocumentError, match="not a public website"):
        load(url)


def test_redirect_to_a_private_address_is_blocked():
    with pytest.raises(DocumentError, match="not a public website"):
        load("https://site.test/", redirect("http://127.0.0.1/admin"))


@pytest.mark.parametrize("url", ["", "file:///etc/passwd", "site.test/prices", "ftp://site.test"])
def test_wrong_address(url):
    with pytest.raises(DocumentError, match="must start with"):
        load(url)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx2.Response(404), "answered 404"),
        (httpx2.Response(200, headers={"Content-Type": "image/png"}, content=b"x"), "not a web"),
    ],
)
def test_unusable_answers(answer, message):
    with pytest.raises(DocumentError, match=message):
        load("https://site.test/", answer)


def test_endless_redirects_stop():
    with pytest.raises(DocumentError, match="too many times"):
        load("https://site.test/", *[redirect("https://site.test/")] * 10)


@pytest.mark.parametrize("announce_size", [True, False])
def test_large_download_stops(monkeypatch, announce_size):
    monkeypatch.setattr(fetch, "MAX_BYTES", 10)
    answer = httpx2.Response(200, text="x" * 100)
    if not announce_size:
        del answer.headers["Content-Length"]
    with pytest.raises(DocumentError, match="larger"):
        load("https://site.test/", answer)
