"""Checks the passage numbers in an answer, like [2], while the model is still writing.

A number that the agent never gave to the model is removed before the customer sees it. The check
proves that the passage exists and was found for this answer, not that it says the same thing.
"""

import re

# [2], and also [1, 2] or [1-3], because a model does not always follow the asked format.
MARKER = re.compile(r"\s*\[\s*([0-9]+(?:\s*[,;–-]\s*[0-9]+)*)\s*\]")
# The end of the text, if it can still become a marker with the next piece. The spaces belong to
# it, so that "so'm [9]." becomes "so'm." and not "so'm .".
UNFINISHED = re.compile(r"\s*(?:\[[0-9\s,;–-]*)?$")


def without_citations(answer: str) -> str:
    """For old answers: in a new one, the same number would mean another passage."""
    return MARKER.sub("", answer)


class CitationCheck:
    """Use one for a whole answer: feed() for every piece, flush() when a model call is over."""

    def __init__(self) -> None:
        self.cited: list[int] = []  # Every number once, in the order of the answer.
        self.unknown: list[str] = []  # What we removed.
        self._held = ""

    def feed(self, piece: str, known: int) -> str:
        """Gives the text that is safe to show. The passages 1 to `known` exist."""
        text = self._held + piece
        end = UNFINISHED.search(text).start()
        self._held = text[end:]
        return MARKER.sub(lambda marker: self._check(marker, known), text[:end])

    def flush(self) -> str:
        """The spaces we held back. A marker that was never finished is dropped."""
        spaces = self._held.partition("[")[0]
        self._held = ""
        return spaces

    def _check(self, marker: re.Match[str], known: int) -> str:
        good: list[int] = []
        for part in re.split(r"[,;]", marker[1]):
            # "2" is a range from 2 to 2. More than 4 digits can never be one of our numbers.
            ends = [int(n) if len(n) <= 4 else 9999 for n in re.findall(r"[0-9]+", part)]
            first, last = ends[0], ends[-1]
            good += [n for n in range(1, known + 1) if first <= n <= last and n not in good]
            if not 1 <= first <= last <= known:
                self.unknown.append(part.strip()[:20])
        self.cited += [n for n in good if n not in self.cited]
        if not good:
            return ""
        spaces = marker[0].partition("[")[0]
        return spaces + "".join(f"[{n}]" for n in good)
