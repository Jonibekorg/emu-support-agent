"""Checks eval/questions.json against the live documents. It uses no AI and no database.

  .\\backend\\.venv\\Scripts\\python.exe eval\\check_questions.py

It downloads both documents from emu.uz with the same code as our app. A proof must be in the
document word for word, only once, and inside one chunk, so that a search can find it whole.
The code cannot see if a proof really answers the question: a person must read that.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from app.ingest.chunk import split_text
from app.ingest.fetch import url_to_text
from app.language import ENGLISH, RUSSIAN, UZBEK_CYRILLIC, UZBEK_LATIN, answer_language
from app.prices import calculate_prices

QUESTIONS = Path(__file__).with_name("questions.json")
LANGUAGES = {"uz": UZBEK_LATIN, "uz-Cyrl": UZBEK_CYRILLIC, "ru": RUSSIAN, "en": ENGLISH}


def find_problems(question: dict, texts: dict[str, str], chunks: dict[str, list[str]]) -> list[str]:
    problems = []
    for proof in question["proofs"]:
        name, text = proof["document"], proof["text"]
        found = texts[name].count(text) if text else 0
        if found != 1:
            problems.append(f"found {found} times in {name}: {text!r}")
        elif not any(text in chunk for chunk in chunks[name]):
            problems.append(f"not inside one chunk of {name}: {text!r}")

    not_answerable = question["topic"] == "not_answerable"
    if not_answerable != (question["action"] in ("ticket", "refuse")):
        problems.append(f"the action {question['action']!r} does not fit the topic")
    if not_answerable == bool(question["proofs"]):
        problems.append("only an answerable question has proofs, and it needs at least one")
    if not question["expected"] or (not_answerable and not question.get("why_not")):
        problems.append("the expected answer or the reason is missing")

    # The app must also understand in which language to answer.
    *earlier, message = question["messages"]
    if answer_language(message, earlier) != LANGUAGES[question["language"]]:
        problems.append(f"the app would answer in {answer_language(message, earlier)}")

    if price := question.get("domestic_price"):
        zone = {"zone": "", "first_kg": price["first_kg"], "next_kg": price["next_kg"]}
        result = calculate_prices(
            {"weight_kg": price["weight_kg"], "zones": [zone]},
            [proof["text"] for proof in question["proofs"]],
        )
        if "error" in result:
            problems.append(result["error"])
        elif result["totals"][0]["total"] != price["total"]:
            problems.append(f"the total must be {result['totals'][0]['total']}")
        if not question["expected"].startswith(price["total"]):
            problems.append("the expected answer does not start with the total")
    return problems


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    questions = data["questions"]
    texts = {name: url_to_text(url).text for name, url in data["documents"].items()}
    chunks = {name: split_text(text) for name, text in texts.items()}

    failed = 0
    for question in questions:
        problems = find_problems(question, texts, chunks)
        failed += bool(problems)
        print(f"{'; '.join(problems) or 'ok'} | {question['id']}")

    topics = Counter(question["topic"] for question in questions)
    print("\nTopics:", dict(topics))
    print("Languages:", dict(Counter(question["language"] for question in questions)))
    print("Written by:", dict(Counter(question["author"] for question in questions)))
    print("Follow-ups:", sum(len(question["messages"]) > 1 for question in questions))
    print("Proofs:", sum(len(question["proofs"]) for question in questions))
    if len({question["id"] for question in questions}) != 25 or len(questions) != 25:
        sys.exit("There must be 25 questions with different ids.")
    if topics["not_answerable"] != 5:
        sys.exit("5 questions must be not answerable.")
    if failed:
        sys.exit(f"{failed} questions have a problem.")
    print("All 25 questions are ok.")


if __name__ == "__main__":
    main()
