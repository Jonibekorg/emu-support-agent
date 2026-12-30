import pytest

from app.ingest.chunk import split_text

RUSSIAN = "Доставка посылки по Узбекистану занимает от 24 до 36 часов. "
UZBEK = "Jo‘natma O‘zbekiston bo‘ylab 24-36 soat ichida yetkaziladi.\n"


@pytest.mark.parametrize("sentence", [RUSSIAN, UZBEK])
def test_chunks_are_exact_pieces_and_lose_no_text(sentence):
    text = "".join(f"{number}: {sentence}" for number in range(100)).strip()
    chunks = split_text(text)

    covered = 0
    for chunk in chunks:
        assert 0 < len(chunk) <= 800
        start = text.index(chunk)
        # Only spaces may be missing between two chunks.
        assert not text[covered:start].strip()
        covered = start + len(chunk)
    assert covered == len(text)


def test_neighbours_share_some_text():
    text = " ".join(f"word{number}" for number in range(500))
    first, second = split_text(text)[:2]
    shared = second[: second.index(first.split()[-1])]
    assert 50 <= len(shared) <= 100
    assert shared in first


def test_cuts_between_paragraphs_when_possible():
    first, second = "a " * 300, "b " * 300
    chunks = split_text(f"{first.strip()}\n\n{second.strip()}", overlap=0)
    assert chunks == [first.strip(), second.strip()]


def test_chunks_start_with_a_whole_table_row():
    row = (
        "Tariff: Office; Weight: {} kg; Zone 0: 22 000; Zone 1: 25 000; Zone 2: 27 000; Zone 3: 29"
    )
    chunks = split_text("\n".join(row.format(number) for number in range(50)))
    assert len(chunks) > 2
    assert all(chunk.startswith("Tariff: Office") for chunk in chunks)


def test_one_very_long_word_is_cut():
    assert [len(chunk) for chunk in split_text("x" * 2000, overlap=0)] == [800, 800, 400]


def test_short_and_empty_text():
    assert split_text("  Short text. ") == ["Short text."]
    assert split_text(" \n ") == []


@pytest.mark.parametrize("overlap", [-1, 400, 900])
def test_wrong_overlap_is_rejected(overlap):
    with pytest.raises(ValueError):
        split_text("text", overlap=overlap)
