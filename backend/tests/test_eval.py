"""The grading of eval/run_eval.py. A wrong grade would give a wrong result table."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[2] / "eval"
_spec = importlib.util.spec_from_file_location("run_eval", FOLDER / "run_eval.py")
run_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_eval)
QUESTIONS = json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))["questions"]


def question(**changes):
    return {
        "id": "test",
        "topic": "price",
        "language": "uz",
        "action": "answer",
        "messages": ["?"],
        "expected": "85 000",
        "check": {"must": [r"\b85000\b"]},
        "proofs": [{"text": "49 000"}, {"text": "9 000 10 000"}],
    } | changes


@pytest.mark.parametrize(
    "text", ["85 000 so'm [1]", "85\u00a0000", "85,000", "85.000 сум", "85000"]
)
def test_all_ways_to_write_a_price(text):
    assert run_eval.grade(question(), run_eval.Answer(f"Narxi {text}")).good


@pytest.mark.parametrize("text", ["185 000", "85 000 000", "8 500", "850 00", ""])
def test_another_price_is_bad(text):
    assert not run_eval.grade(question(), run_eval.Answer(f"Narxi {text}")).good


def test_a_citation_number_is_not_a_fact():
    three = question(check={"must": [r"\b3\b"]})
    assert not run_eval.grade(three, run_eval.Answer("Soon [3].")).good


def test_proofs_found_and_cited():
    sources = [{"number": 1, "content": "a 49 000 b"}, {"number": 2, "content": "9 000 10 000"}]
    result = run_eval.grade(question(), run_eval.Answer("85 000", sources, cited=[2]))
    assert (result.proofs, result.found, result.cited) == (2, 2, 1)


@pytest.mark.parametrize(
    ("action", "ticket", "good"),
    [("ticket", True, True), ("ticket", False, False), ("refuse", True, False)]
    + [("refuse", False, True), ("answer", True, True)],
)
def test_tickets(action, ticket, good):
    asked = question(action=action, proofs=[], check={"must": [], "must_not": [r"\d+000"]})
    assert run_eval.grade(asked, run_eval.Answer("Sorry", ticket=ticket)).good is good
    assert not run_eval.grade(asked, run_eval.Answer("50 000", ticket=ticket)).good


def test_every_question_has_rules_that_work():
    for q in QUESTIONS:
        for rule in q["check"]["must"] + q["check"].get("must_not", []):
            re.compile(rule)
            assert rule == run_eval.simple(rule) or "\\" in rule  # Answers become small letters.
        if q["action"] != "ticket":
            assert not run_eval.grade(q, run_eval.Answer("")).good


def test_report_counts():
    rows = []
    for q, text in ((question(), "Narxi 85 000"), (question(topic="general"), "I do not know")):
        answer = run_eval.Answer(text, seconds=2)
        rows.append((q, answer, run_eval.grade(q, answer)))
    text = run_eval.report(rows, "http://x")
    assert "all questions** | **1 of 2**" in text
    assert "| Prices | 1 of 1 |" in text
    assert "| Not answerable | 0 of 0 |" in text
    assert "| Average time of an answer | 2.0 s |" in text


@pytest.mark.parametrize(
    ("language", "text", "right"),
    [("ru", "Цена в EMU: 5", True), ("ru", "Narxi 5", False), ("uz", "Narxi 5", True)]
    + [("en", "Цена 5", False), ("uz-Cyrl", "Нархи 5", True)],
)
def test_language(language, text, right):
    assert run_eval.is_right_language(language, text) is right


def test_all_zones_instead_of_the_right_one_is_bad():
    q = next(q for q in QUESTIONS if q["id"] == "bukhara-door-5kg")
    assert run_eval.grade(q, run_eval.Answer("Цена 85 000 сум")).good
    assert not run_eval.grade(q, run_eval.Answer("Цена: 79 000, 85 000 или 93 000 сум")).good


class FakeAssistant:
    def __init__(self, *steps):
        self.steps = list(steps)

    def ask(self, messages):
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def test_one_missing_answer_does_not_end_the_round():
    good, lost = run_eval.Answer("Narxi 85 000"), run_eval.NoAnswerError("busy")
    rows = run_eval.ask_all(FakeAssistant(lost, good, lost, lost, good), [question()] * 5)
    assert [result.good for *_, result in rows] == [False, True, False, False]
    rows = run_eval.ask_all(FakeAssistant(good, run_eval.StopError("daily")), [question()] * 3)
    assert len(rows) == 1
