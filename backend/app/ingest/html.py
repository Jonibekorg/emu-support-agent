"""Gets the readable text and the title out of a web page."""

import re
from itertools import zip_longest

from bs4 import BeautifulSoup, NavigableString, SoupStrainer, Tag

from app.ingest.extract import clean_text

# Menus, code and decoration. We do not look only inside <main>: some sites (emu.uz is one)
# send the real text in a hidden block outside it, and JavaScript moves it later.
# The top bar of the site is noise, but the <header> of an article holds its title.
NOISE = (
    "script, style, noscript, template, svg, iframe, nav, footer, [aria-hidden=true], "
    "header:not(article header, main header)"
)
HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
# These start a new paragraph, so the splitter prefers to cut there.
PARAGRAPHS = [*HEADINGS, "section", "article", "details", "table"]
LINES = ["p", "div", "li", "ul", "ol", "summary", "tr", "blockquote", "pre", "dt", "dd"]


def html_to_text(html: str | bytes) -> tuple[str, str]:
    """Returns (title, text)."""
    soup = BeautifulSoup(html, "html.parser")
    title = " ".join(soup.title.get_text().split()) if soup.title else ""

    for tag in soup.select(NOISE):
        tag.decompose()
    for button in soup.find_all("button"):
        # A question in an opening list is often a button inside a heading: keep those.
        if not button.find_parent(HEADINGS):
            button.decompose()

    # Line breaks in the source mean nothing on a page; only tags make new lines.
    for node in soup.find_all(string=True):
        # The exact type matters: comments are strings too, and must not become text.
        if type(node) is NavigableString:
            node.replace_with(re.sub(r"\s+", " ", node))
    for table in soup.find_all("table"):
        if not table.find_parent("table"):  # An inner table is part of the outer one.
            table.replace_with("\f" + "\n".join(_table_lines(table)) + "\f")
    for tag in soup.find_all([*PARAGRAPHS, *LINES, "br"]):
        # "\f" marks a new paragraph until the end, when all the gaps are joined.
        gap = "\f" if tag.name in PARAGRAPHS else "\n"
        tag.insert_before(gap)
        tag.insert_after(gap)

    text = (soup.body or soup).get_text()
    text = re.sub(r"\s*\n\s*", lambda gap: "\f" if "\f" in gap[0] else "\n", text)
    text = re.sub(r"\s*\f\s*", "\n\n", text)
    text = clean_text(text, "This page has no readable text.")
    return title, text


def default_version(html: str | bytes) -> str | None:
    """The address of the page's main language version, if the page names one.

    <link rel="alternate" hreflang="x-default" href="..."> is the same in every translation.
    """
    links = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("link"))
    for link in links.find_all("link", rel="alternate", href=True):
        if link.get("hreflang", "").lower() == "x-default":
            return link["href"].strip() or None
    return None


def _table_lines(table: Tag) -> list[str]:
    """Writes the column name next to every value: "Weight: 1 kg; Zone 0: 22 000".

    A chunk can hold the middle of a table, where the header row is not visible.
    """
    lines = []
    headers: list[str] = []
    group = ""
    group_ends_with_tall_cell = False
    tall_cells: dict[int, tuple[int, str]] = {}
    for row in table.find_all("tr"):
        if group_ends_with_tall_cell and 0 not in tall_cells:
            # The tall first cell ("To office") is over, so its groups are over too.
            group, group_ends_with_tall_cell = "", False
        cells = row.find_all(["td", "th"])
        inside_tall_cell = 0 in tall_cells
        values = _row_values(cells, tall_cells)
        if len(cells) == 1 and _span(cells[0], "colspan") > 1:
            # A wide row such as "After 20 kg" is the title of the rows below it.
            group = _cell_text(cells[0]).rstrip(":")
            group_ends_with_tall_cell = inside_tall_cell
            lines.append(group)
        elif not headers and (row.find_parent("thead") or not row.find("td")):
            headers = values
        else:
            pairs = zip_longest(headers, values, fillvalue="")
            line = "; ".join(
                f"{name}: {value}" if name else value for name, value in pairs if value
            )
            lines.append(f"{group} | {line}" if group else line)
    return lines


def _row_values(cells: list[Tag], tall_cells: dict[int, tuple[int, str]]) -> list[str]:
    """One value per column. `tall_cells` remembers cells that continue into the next rows."""
    values: list[str] = []
    waiting = list(cells)
    while waiting or len(values) in tall_cells:
        column = len(values)
        if column in tall_cells:
            rows_left, text = tall_cells.pop(column)
            if rows_left > 1:
                tall_cells[column] = (rows_left - 1, text)
            values.append(text)
            continue
        cell = waiting.pop(0)
        for _ in range(_span(cell, "colspan")):
            if _span(cell, "rowspan") > 1:
                tall_cells[len(values)] = (_span(cell, "rowspan") - 1, _cell_text(cell))
            values.append(_cell_text(cell))
    return values


def _cell_text(cell: Tag) -> str:
    return " ".join(cell.get_text(" ").split())


def _span(cell: Tag, name: str) -> int:
    """How many columns or rows the cell covers. The limit stops absurd values."""
    value = str(cell.get(name, "1"))
    return min(max(int(value), 1), 100) if value.isdecimal() else 1
