"""Asks the assistant all questions from eval/questions.json and grades the answers.

  python eval/run_eval.py                        the live website
  python eval/run_eval.py http://127.0.0.1:8010  our own computer

It needs only Python, nothing else must be installed. A round has 28 messages and takes about 7
minutes, because the free AI allows 15 calls per minute. It uses about 60 to 110 of the 450 AI
calls per day. Every round leaves 25 conversations and some tickets in the admin pages.

It asks for the evaluation key (see the README). Press Enter to go without: then the limits of a
normal visitor count, and one round per day fits.

--only and some ids asks only those questions and writes no report. --name writes to other files in
eval/results, so two versions of the assistant can be compared. --regrade asks nothing and grades
the saved answers again, after a change of the rules.

The grades come from simple rules in the code, not from an AI: "check" in questions.json lists what
an answer must and must not contain. The rules can be wrong, so read the answers in the report too.
"""

import argparse
import json
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from getpass import getpass
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

LIVE = "https://emu-support-api.onrender.com"
FOLDER = Path(__file__).parent
SECONDS_PER_MESSAGE = 13  # A message needs 2 to 4 AI calls. Also below 5 messages per minute.


class StopError(Exception):
    """Going on makes no sense: every other question would fail in the same way."""


class NoAnswerError(Exception):
    """This question got no answer. The next one can still work."""


class TryAgainError(Exception):
    def __init__(self, reason: str, wait_s: int) -> None:
        super().__init__(reason)
        self.wait_s = wait_s


@dataclass
class Answer:
    text: str = ""
    sources: list[dict] = field(default_factory=list)
    cited: list[int] = field(default_factory=list)
    ticket: bool = False
    seconds: float = 0
    error: str = ""  # Why there is no answer.


@dataclass
class Grade:
    problems: list[str]
    proofs: int = 0
    found: int = 0  # How many proofs the search found.
    cited: int = 0  # How many proofs are in a passage that the answer cites.

    @property
    def good(self) -> bool:
        return not self.problems


class Assistant:
    def __init__(self, api: str, key: str) -> None:
        self._api = api
        self._key = key
        self._last = 0.0

    def ask(self, messages: list[str]) -> Answer:
        """One conversation. Returns the answer to the last message."""
        for last_try in (False, True):
            try:
                conversation = None
                for message in messages:
                    answer, conversation = self._send(message, conversation)
                return answer
            except TryAgainError as error:
                if last_try:
                    raise NoAnswerError(f"tried twice, {error}") from error
                print(f"    {error}: waiting {error.wait_s} s", flush=True)
                time.sleep(error.wait_s)
        raise AssertionError("unreachable")

    def _send(self, message: str, conversation: str | None) -> tuple[Answer, str]:
        time.sleep(max(0, self._last + SECONDS_PER_MESSAGE - time.monotonic()))
        self._last = started = time.monotonic()
        body = json.dumps({"message": message, "conversation_id": conversation}).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "emu-eval"}
        if self._key:
            headers["X-Eval-Key"] = self._key
        try:
            # The free server sleeps without visitors and needs about a minute to wake up.
            with urlopen(Request(f"{self._api}/api/chat", body, headers), timeout=200) as response:
                events = read_events(response.read().decode())
        except HTTPError as error:
            raise _refused(error) from error
        except (URLError, TimeoutError, ConnectionError, HTTPException, ValueError) as error:
            # ValueError: the connection ended in the middle of an event.
            raise TryAgainError(f"no whole answer ({type(error).__name__})", 30) from error

        name, data = events[-1]
        if name == "error" and data["code"] == "unavailable":
            raise NoAnswerError("the AI refused, or an error on the server")
        if name != "done":
            raise TryAgainError("the AI is busy", 60)
        answer = Answer(seconds=time.monotonic() - started)
        for name, data in events:
            if name == "conversation":
                conversation = data["id"]
            elif name == "sources":
                answer.sources += data["sources"]
            elif name == "ticket":
                answer.ticket = True
            elif name == "text":
                answer.text += data["text"]
            elif name == "citations":
                answer.cited = data["numbers"]
        return answer, conversation


def _refused(error: HTTPError) -> Exception:
    try:
        detail = json.loads(error.read())["detail"]
        code, wait = detail["code"], detail.get("retry_after_s", 0)
    except (ValueError, KeyError, TypeError, AttributeError):
        # Not our server but something in front of it, for example while it wakes up.
        return TryAgainError(f"the server answered {error.code}", 60)
    if code in ("too_many_messages", "busy") and wait <= 120:
        return TryAgainError(code, wait)
    return StopError(f"The server refused: {code}")


def read_events(stream: str) -> list[tuple[str, dict]]:
    events = []
    for block in stream.strip().split("\n\n"):
        name, _, data = block.partition("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def simple(text: str) -> str:
    """Small letters, one kind of apostrophe, no [2], and 29 000 or 29,000 becomes 29000."""
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub("[’‘ʻʼ`]", "'", re.sub(r"\[\d+\]", "", text))
    return re.sub(r"(?<=\d)[\s,.](?=\d{3}(?!\d))", "", text)


def is_right_language(language: str, text: str) -> bool:
    """Only the alphabet: it cannot tell Uzbek from English."""
    cyrillic = len(re.findall("[\u0400-\u04ff]", text))
    latin = len(re.findall("[a-zA-Z]", text))
    return cyrillic > latin if language in ("ru", "uz-Cyrl") else latin > cyrillic


def grade(question: dict, answer: Answer) -> Grade:
    if answer.error:
        return Grade([f"no answer: {answer.error}"], proofs=len(question["proofs"]))
    text, rules = simple(answer.text), question["check"]
    problems = [f"missing: {rule}" for rule in rules["must"] if not re.search(rule, text)]
    for rule in rules.get("must_not", []):
        if found := re.search(rule, text):
            problems.append(f"must not say: {found[0]}")
    if not is_right_language(question["language"], answer.text):
        problems.append("wrong language")
    if question["action"] == "ticket" and not answer.ticket:
        problems.append("no ticket")
    if question["action"] == "refuse" and answer.ticket:
        problems.append("a ticket was opened")

    proofs = [proof["text"] for proof in question["proofs"]]
    all_texts = [source["content"] for source in answer.sources]
    cited = [s["content"] for s in answer.sources if s["number"] in answer.cited]
    return Grade(
        problems,
        proofs=len(proofs),
        found=sum(any(proof in text for text in all_texts) for proof in proofs),
        cited=sum(any(proof in text for text in cited) for proof in proofs),
    )


def report(rows: list[tuple[dict, Answer, Grade]], about: str) -> str:
    def part(chosen: list) -> str:
        return f"{sum(chosen)} of {len(chosen)}"

    answerable = [row for row in rows if row[0]["action"] == "answer"]
    lines = [
        "# Evaluation",
        "",
        f"Written by `eval/run_eval.py`. {about}",
        "",
        "One round, graded by the rules in `eval/questions.json`. The next round can give other",
        "answers. A proof is the text we chose in the documents: another passage can say the same,",
        "so an answer can be good without it.",
        "",
        "| What | Result |",
        "|---|---|",
        f"| **Good answers, all questions** | **{part([g.good for _, _, g in rows])}** |",
    ]
    names = {"price": "Prices", "general": "Other questions", "not_answerable": "Not answerable"}
    for topic, name in names.items():
        lines.append(f"| {name} | {part([g.good for q, _, g in rows if q['topic'] == topic])} |")
    follow_ups = [g.good for q, _, g in rows if len(q["messages"]) > 1]
    lines += [
        f"| Follow-up questions (also counted above) | {part(follow_ups)} |",
        f"| The search found every proof | {part([g.found == g.proofs for *_, g in answerable])} |",
        f"| The answer cites a proof | {part([g.cited > 0 for *_, g in answerable])} |",
        f"| A ticket that was not needed | {part([a.ticket for _, a, _ in answerable])} |",
        f"| Average time of an answer | {sum(a.seconds for _, a, _ in rows) / len(rows):.1f} s |",
        "",
        "| # | Question | Grade | Proofs found | Proofs cited |",
        "|---|---|---|---|---|",
    ]
    for number, (q, _, g) in enumerate(rows, 1):
        verdict = "good" if g.good else "**bad**"
        found, cited = (f"{n} of {g.proofs}" if g.proofs else "-" for n in (g.found, g.cited))
        lines.append(f"| {number} | {q['id']} | {verdict} | {found} | {cited} |")
    lines += ["", "## Answers"]
    for number, (q, a, g) in enumerate(rows, 1):
        lines += ["", f"### {number}. {q['id']}: {'; '.join(g.problems) or 'good'}", ""]
        lines += [f"- Customer: {message}" for message in q["messages"]]
        lines.append(f"- Assistant: {' '.join(a.text.split()) or '(no answer)'}")
        lines.append(f"- Expected: {q['expected']}")
        if a.ticket:
            lines.append("- A ticket was opened.")
    return "\n".join(lines) + "\n"


def save(path: Path, about: str, rows: list[tuple[dict, Answer, Grade]]) -> None:
    answers = {question["id"]: asdict(answer) for question, answer, _ in rows}
    data = json.dumps({"about": about, "answers": answers}, ensure_ascii=False, indent=1)
    path.write_text(data + "\n", encoding="utf-8", newline="\n")


def ask_all(assistant: Assistant, questions: list[dict]) -> list[tuple[dict, Answer, Grade]]:
    """Ends early if two questions in a row got no answer, or if the server refuses all."""
    rows = []
    for question in questions:
        try:
            answer = assistant.ask(question["messages"])
        except NoAnswerError as error:
            answer = Answer(error=str(error))
        except StopError as error:
            print(f"Stopped. {error}")
            break
        result = grade(question, answer)
        rows.append((question, answer, result))
        print(
            f"{'; '.join(result.problems) or 'good'} | {question['id']} | "
            f"proofs found {result.found}, cited {result.cited} of {result.proofs}\n"
            f"    {' '.join(answer.text.split())}",
            flush=True,
        )
        if len(rows) > 1 and rows[-1][1].error and rows[-2][1].error:
            print("Stopped: two questions in a row got no answer. The daily limit or the AI key?")
            break
    return rows


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("api", nargs="?", default=LIVE)
    parser.add_argument("--only", nargs="+", metavar="ID", default=[])
    parser.add_argument("--name", default="evaluation")
    parser.add_argument("--regrade", action="store_true")
    options = parser.parse_args()
    api, address = options.api.rstrip("/"), urlsplit(options.api)
    on_this_computer = address.hostname in ("127.0.0.1", "localhost")
    if address.scheme != "https" and not on_this_computer:
        sys.exit("The address must start with https://, or everybody on the way can read the key.")
    if not re.fullmatch(r"[\w-]+", options.name):
        sys.exit("--name may only have letters, numbers, - and _")
    raw, table = (FOLDER / "results" / f"{options.name}{end}" for end in (".json", ".md"))

    questions = json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))["questions"]
    if unknown := set(options.only) - {question["id"] for question in questions}:
        sys.exit(f"Unknown questions: {', '.join(sorted(unknown))}")
    wanted = [q for q in questions if not options.only or q["id"] in options.only]

    if options.regrade:
        saved = json.loads(raw.read_text(encoding="utf-8"))
        answers = {id_: Answer(**answer) for id_, answer in saved["answers"].items()}
        rows = [(q, answers[q["id"]], grade(q, answers[q["id"]])) for q in questions]
        about = saved["about"]
    else:
        # Our own computer has no key. The pause between messages fits the limits of a visitor.
        key = ""
        if not on_this_computer:
            key = getpass("Evaluation key (hidden, Enter for none): ").strip()
        if not key.isascii() or (key and not key.isprintable()):
            sys.exit("The key has a strange character. Copy it again.")
        server = "a copy of the database on our own computer" if on_this_computer else api
        about = f"{time.strftime('%d.%m.%Y %H:%M', time.gmtime())} UTC, server: {server}."
        rows = ask_all(Assistant(api, key), wanted)

    print(f"\n{sum(result.good for *_, result in rows)} of {len(rows)} answers are good.")
    if len(rows) < len(wanted):
        sys.exit(f"{len(wanted) - len(rows)} questions were not asked, so no report was written.")
    if not options.only:
        save(raw, about, rows)
        table.write_text(report(rows, about), encoding="utf-8", newline="\n")
        print(f"The report is in {table}")


if __name__ == "__main__":
    main()
