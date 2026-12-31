"""The check of passage numbers. The model can cut its text at any place."""

import pytest

from app.citations import CitationCheck


def check(pieces, known=5):
    citations = CitationCheck()
    text = "".join(citations.feed(piece, known) for piece in pieces) + citations.flush()
    return text, citations.cited, citations.unknown


@pytest.mark.parametrize(
    ("text", "shown", "cited", "unknown"),
    [
        ("22 000 so'm [2].", "22 000 so'm [2].", [2], []),
        ("A [3], B [1], C [3].", "A [3], B [1], C [3].", [3, 1], []),
        ("A [1][2].", "A [1][2].", [1, 2], []),
        ("A [1, 2; 4].", "A [1][2][4].", [1, 2, 4], []),
        ("A [2-4] B [1–2].", "A [2][3][4] B [1][2].", [2, 3, 4, 1], []),
        ("A [6]. B [0].", "A. B.", [], ["6", "0"]),
        ("A [1, 9].", "A [1].", [1], ["9"]),
        ("A [4-999999999].", "A [4][5].", [4, 5], ["4-999999999"]),
        ("A [99999999999999999999].", "A.", [], ["99999999999999999999"]),
        ("[ 2 ] A", "[2] A", [2], []),
        ("A [1", "A", [], []),
        ("A \n\nB ", "A \n\nB ", [], []),
        # Not citations, so they stay as they are.
        ("[22 000] [link] [] [a1] 1] [-", "[22 000] [link] [] [a1] 1]", [], []),
    ],
)
def test_result_does_not_depend_on_where_the_text_is_cut(text, shown, cited, unknown):
    whole = check([text])
    assert (whole[0].rstrip(" "), *whole[1:]) == (shown.rstrip(" "), cited, unknown)
    assert check(list(text)) == whole
    for cut in range(len(text)):
        assert check([text[:cut], text[cut:]]) == whole


def test_a_number_is_valid_only_after_its_passage_was_found():
    citations = CitationCheck()
    assert citations.feed("A [6]. ", known=5) == "A."
    assert citations.feed("B [6].", known=10) == " B [6]."
    assert (citations.cited, citations.unknown) == ([6], ["6"])


def test_normal_text_is_not_held_back():
    assert CitationCheck().feed("Narxi 22 000", known=5) == "Narxi 22 000"
