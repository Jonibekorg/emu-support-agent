import io

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.ingest import extract
from app.ingest.extract import DocumentError, file_to_text, pdf_to_text
from app.ingest.html import html_to_text


def make_pdf(text: str = "", password: str | None = None) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    if text:
        font = {"/Type": "/Font", "/Subtype": "/Type1", "/BaseFont": "/Helvetica"}
        font = DictionaryObject({NameObject(k): NameObject(v) for k, v in font.items()})
        fonts = DictionaryObject({NameObject("/F1"): font})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_text():
    assert pdf_to_text(make_pdf("Up to 1 kg: 22 000 UZS")) == "Up to 1 kg: 22 000 UZS"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "not a PDF"),
        (b"PK\x03\x04 word file", "not a PDF"),
        (b"%PDF-1.7 broken", "damaged"),
        (make_pdf(), "no text"),
        (make_pdf("secret", password="1234"), "password"),
    ],
)
def test_bad_pdf_gives_a_clear_error(data, message):
    with pytest.raises(DocumentError, match=message):
        pdf_to_text(data)


def test_text_is_cleaned():
    data = "\ufeffЦена:\u00a0 22\u00a0000\r\n\r\n\r\n\r\nJo\u00adnatma  narxi\x07".encode()
    assert file_to_text(data) == "Цена: 22 000\n\nJonatma narxi"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b" \n ", "no text"),
        (b"abc\x00def", "not a PDF or a text file"),
        ("Привет".encode("cp1251"), "UTF-8"),
    ],
)
def test_bad_text_file_gives_a_clear_error(data, message):
    with pytest.raises(DocumentError, match=message):
        file_to_text(data)


@pytest.mark.parametrize("read", [pdf_to_text, file_to_text])
def test_too_large_file_is_rejected(monkeypatch, read):
    monkeypatch.setattr(extract, "MAX_BYTES", 10)
    with pytest.raises(DocumentError, match="larger"):
        read(b"%PDF-" + b"x" * 10)


def test_html_keeps_hidden_content_and_drops_noise():
    """emu.uz sends the real text in a hidden block outside <main>."""
    html = """<html><head><title> FAQ
      page </title><style>p{}</style></head><body><nav>Menu</nav>
      <main><!--$?--><template>loading</template></main>
      <div hidden id="S:0"><h2><button>How much
        is it?</button></h2><p>Read <a href="/x">the price
        list</a>, please.</p><button>Order</button></div>
      <script>code()</script><footer>Contacts</footer></body></html>"""
    assert html_to_text(html) == ("FAQ page", "How much is it?\n\nRead the price list, please.")


def test_html_table_keeps_column_names_next_to_values():
    html = """<body><table>
      <tr><th>Tariff</th><th>Weight</th><th>Zone 0</th><th>Zone 1</th></tr>
      <tr><td rowspan="4">Office</td><td>1 kg</td><td>22 000</td><td>25 000</td></tr>
      <tr><td>Next 1 kg</td><td>3 000</td><td>6 000</td></tr>
      <tr><td colspan="3">After 20 kg:</td></tr>
      <tr><td>1 kg</td><td>2 000</td><td>5 000</td></tr>
      <tr><td>Door</td><td>1 kg</td><td>32 000</td><td>35 000</td></tr>
    </table></body>"""
    assert html_to_text(html)[1].splitlines() == [
        "Tariff: Office; Weight: 1 kg; Zone 0: 22 000; Zone 1: 25 000",
        "Tariff: Office; Weight: Next 1 kg; Zone 0: 3 000; Zone 1: 6 000",
        "After 20 kg",
        "After 20 kg | Tariff: Office; Weight: 1 kg; Zone 0: 2 000; Zone 1: 5 000",
        "Tariff: Door; Weight: 1 kg; Zone 0: 32 000; Zone 1: 35 000",
    ]


def test_html_keeps_the_title_of_an_article_but_not_the_site_header():
    html = """<header>Login</header><article><header><h1>Prices</h1></header><p>22 000</p></article>
      <footer>Contacts</footer>"""
    assert html_to_text(html)[1] == "Prices\n\n22 000"


def test_html_paragraphs_get_an_empty_line_and_lines_do_not():
    html = """<div><details><summary>Is it free?</summary><div><p>Yes.</p><p>In the app.</p></div>
      </details><details><summary>How long?</summary><ul><li>1 day</li><li>2 days</li></ul>
      </details></div>"""
    expected = "Is it free?\nYes.\nIn the app.\n\nHow long?\n1 day\n2 days"
    assert html_to_text(html)[1] == expected


def test_html_without_text():
    with pytest.raises(DocumentError, match="no readable text"):
        html_to_text("<body><script>app()</script></body>")
