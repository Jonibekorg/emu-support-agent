"""Gets clean text out of a PDF or a text file."""

import io
import re
import unicodedata

from pypdf import PdfReader

MAX_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 300

# Control characters (Postgres rejects the zero byte) and invisible ones that break search.
INVISIBLE = re.compile("[\x00-\x08\x0e-\x1f\x7f\u00ad\u200b\u2060\ufeff]")


class DocumentError(ValueError):
    """The document cannot be used. The message is safe to show to the admin."""


def pdf_to_text(data: bytes) -> str:
    check_size(data)
    if b"%PDF-" not in data[:1024]:
        raise DocumentError("This file is not a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)
        if page_count <= MAX_PDF_PAGES:
            text = "\n\n".join(page.extract_text() for page in reader.pages)
    except Exception as error:  # A broken PDF can fail in many different ways inside pypdf.
        raise DocumentError("This PDF is damaged or protected by a password.") from error
    if page_count > MAX_PDF_PAGES:
        raise DocumentError(f"This PDF has more than {MAX_PDF_PAGES} pages.")
    return clean_text(text, "This PDF has no text. It may be a scan (only pictures).")


def file_to_text(data: bytes) -> str:
    check_size(data)
    if b"\x00" in data:
        raise DocumentError("This is not a PDF or a text file. Save a Word document as PDF first.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DocumentError("Save the text file as UTF-8 and try again.") from error
    return clean_text(text)


def check_size(data: bytes) -> None:
    if len(data) > MAX_BYTES:
        raise DocumentError(f"The document is larger than {MAX_BYTES // 1024 // 1024} MB.")


def clean_text(text: str, empty_message: str = "The document has no text.") -> str:
    """One space between words, at most one empty line, no invisible characters."""
    # Some PDFs contain half characters that cannot be saved as UTF-8.
    text = text.encode("utf-8", "ignore").decode("utf-8")
    # NFC: a letter like й can be stored as one or two characters; always use one.
    text = INVISIBLE.sub("", unicodedata.normalize("NFC", text))
    lines = (" ".join(line.split()) for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if not text:
        raise DocumentError(empty_message)
    return text
