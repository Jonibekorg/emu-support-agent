"""Downloads a public web address and gets its title, text and page key."""

import ipaddress
import socket
import time
from pathlib import PurePosixPath
from typing import NamedTuple
from urllib.parse import unquote

import httpx2

from app.ingest.extract import MAX_BYTES, DocumentError, file_to_text, pdf_to_text
from app.ingest.html import default_version, html_to_text

MAX_REDIRECTS = 5
# One slow read may take 15 seconds; the whole download may take 2 minutes.
READ_TIMEOUT_S = 15
TOTAL_TIMEOUT_S = 120


class WebDocument(NamedTuple):
    title: str
    text: str
    page_key: str  # The same for all language versions of one page.


def url_to_text(url: str, transport: httpx2.BaseTransport | None = None) -> WebDocument:
    """Tests pass a fake transport, so they never use the internet."""
    data, content_type, final_url = _download(url.strip(), transport)
    # A file can redirect to a storage address that changes with every upload (the emu.uz price
    # card does), so its key is the address we asked for.
    page_key = _page_key(url.strip())
    file_name = unquote(PurePosixPath(httpx2.URL(url.strip()).path).name)

    if content_type == "application/pdf" or data.startswith(b"%PDF-"):
        return WebDocument(file_name or url, pdf_to_text(data), page_key)
    if content_type in ("text/html", "application/xhtml+xml"):
        title, text = html_to_text(data)
        page_key = _page_key(final_url, default_version(data))
        return WebDocument(title or url, text, page_key)
    if content_type == "text/plain":
        return WebDocument(file_name or url, file_to_text(data), page_key)
    raise DocumentError("This address is not a web page, a PDF or a text file.")


def _page_key(url: str, default_version: str | None = None) -> str:
    """The address of the main language version, or else the address of the page itself."""
    try:
        address = httpx2.URL(url).join(default_version or "")
    except httpx2.InvalidURL:  # The page names a broken address: do not use it.
        address = httpx2.URL(url)
    return str(address.copy_with(fragment=None))


def _download(url: str, transport: httpx2.BaseTransport | None) -> tuple[bytes, str, str]:
    """Returns the content, its type and the address after all redirects."""
    deadline = time.monotonic() + TOTAL_TIMEOUT_S
    try:
        # trust_env=False: ignore proxy settings, they would skip our address check.
        with httpx2.Client(transport=transport, timeout=READ_TIMEOUT_S, trust_env=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                # Check every step: a public page can redirect to a private address.
                _check_address(url)
                with client.stream("GET", url) as response:
                    if response.has_redirect_location:
                        url = str(response.url.join(response.headers["location"]))
                        continue
                    if response.status_code != 200:
                        raise DocumentError(f"The website answered {response.status_code}.")
                    content_type = response.headers.get("content-type", "").split(";")[0]
                    data = _read(response, deadline)
                    return data, content_type.strip().lower(), url
    except (httpx2.HTTPError, httpx2.InvalidURL) as error:
        raise DocumentError("The website could not be opened.") from error
    raise DocumentError("This address redirects too many times.")


def _read(response: httpx2.Response, deadline: float) -> bytes:
    """Stops early, so a huge or endless file cannot fill the memory."""
    too_large = DocumentError(f"The document is larger than {MAX_BYTES // 1024 // 1024} MB.")
    announced_size = response.headers.get("content-length", "")
    if announced_size.isdecimal() and int(announced_size) > MAX_BYTES:
        raise too_large

    data = bytearray()
    for part in response.iter_bytes():
        data += part
        if len(data) > MAX_BYTES:  # The announced size can be missing or wrong.
            raise too_large
        if time.monotonic() > deadline:
            raise DocumentError("The website is too slow.")
    return bytes(data)


def _check_address(url: str) -> None:
    """Only public websites. Without this, an address like http://127.0.0.1 or a cloud
    provider's internal address would let someone read private pages through our server."""
    parsed = httpx2.URL(url)
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise DocumentError("The address must start with http:// or https://")
    try:
        found = socket.getaddrinfo(parsed.host, parsed.port or 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise DocumentError("This website does not exist.") from error
    if not all(ipaddress.ip_address(entry[4][0]).is_global for entry in found):
        raise DocumentError("This address is not a public website.")
