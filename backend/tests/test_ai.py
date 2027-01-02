"""The Gemini client, tested with a fake internet connection."""

import json
from decimal import Decimal

import httpx2
import pytest
from pydantic import SecretStr

from app import ai
from app.ai import BATCH_SIZE, AiBusyError, AiError, GeminiClient, Tool, Turn
from app.db.models import EMBEDDING_SIZE
from app.logs import logger

KEY = "very-secret-key"


def good_answer(request: httpx2.Request) -> httpx2.Response:
    """The vectors are numbered, so a test can check their order."""
    count = len(json.loads(request.content)["requests"])
    vectors = [{"values": [float(i)] * EMBEDDING_SIZE} for i in range(count)]
    usage = {"promptTokenCount": 10 * count}
    return httpx2.Response(200, json={"embeddings": vectors, "usageMetadata": usage})


def rate_limit(quota: str = "PerMinute", delay: str = "7s") -> httpx2.Response:
    details = [{"violations": [{"quotaId": f"EmbedRequests{quota}"}]}, {"retryDelay": delay}]
    return httpx2.Response(429, json={"error": {"message": KEY, "details": details}})


class FakeGoogle:
    """Gives the prepared answers first, then good ones. Remembers requests and waits."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests: list[httpx2.Request] = []
        self.waits: list[float] = []

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        answer = self.answers.pop(0) if self.answers else good_answer(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def client(self, key: str = KEY) -> GeminiClient:
        return GeminiClient(SecretStr(key), httpx2.MockTransport(self.answer), self.waits.append)

    def embed(self, chunks: list[str], key: str = KEY):
        return list(self.client(key).embed_document("Tariffs", chunks))


def test_request_has_the_title_the_text_and_the_size():
    google = FakeGoogle()
    google.embed(["1 kg: 22 000"])
    [request] = google.requests
    [item] = json.loads(request.content)["requests"]
    assert item["content"]["parts"] == [{"text": "Tariffs\n1 kg: 22 000"}]
    assert item["taskType"] == "RETRIEVAL_DOCUMENT"
    assert item["outputDimensionality"] == EMBEDDING_SIZE
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)


def test_many_chunks_need_two_calls_and_keep_their_order():
    first, second = FakeGoogle().embed(["text"] * (BATCH_SIZE + 1))
    assert [vector[0] for vector in first.vectors] == list(range(BATCH_SIZE))
    assert len(second.vectors) == 1


def test_cost_uses_real_tokens_and_the_paid_price():
    [batch] = FakeGoogle().embed(["a", "b"])
    assert batch.input_tokens == 20
    assert batch.cost_usd == Decimal("0.000003")  # 20 tokens at $0.15 per million


def test_missing_token_count_is_never_free():
    vectors = [{"values": [0.1] * EMBEDDING_SIZE}]
    [batch] = FakeGoogle(httpx2.Response(200, json={"embeddings": vectors})).embed(["text"])
    assert batch.input_tokens == len("Tariffs\ntext")
    assert batch.cost_usd > 0


def test_rate_limit_waits_as_long_as_google_says(caplog, monkeypatch):
    monkeypatch.setattr(logger, "propagate", True)  # So that caplog can see our logs.
    google = FakeGoogle(rate_limit(delay="7s"))
    assert len(google.embed(["a"])) == 1
    assert google.waits == [7]
    assert caplog.records[0].fields["limits"] == ["EmbedRequestsPerMinute"]


@pytest.mark.parametrize(
    "problem", [httpx2.Response(503), httpx2.ReadTimeout("slow")], ids=["503", "timeout"]
)
def test_short_problems_are_tried_again(problem):
    google = FakeGoogle(problem)
    assert len(google.embed(["a"])) == 1
    assert 1 <= google.waits[0] <= 2


def test_it_stops_after_three_tries():
    google = FakeGoogle(*[rate_limit() for _ in range(9)])
    with pytest.raises(AiError, match="busy"):
        google.embed(["a"])
    assert (len(google.requests), len(google.waits)) == (3, 2)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (rate_limit("PerDay"), "daily limit"),
        (rate_limit(delay="3600s"), "busy"),
        (httpx2.Response(400, json={"error": {"message": KEY}}), "GEMINI_API_KEY"),
        (httpx2.Response(200, text="not json"), "unexpected"),
        (httpx2.Response(200, json={"embeddings": []}), "unexpected"),
        (httpx2.Response(200, json={"embeddings": [{"values": [0.1] * 3072}]}), "unexpected"),
    ],
    ids=["daily limit", "very long wait", "wrong key", "no json", "too few", "wrong size"],
)
def test_no_second_try_when_it_cannot_help(answer, message, capsys):
    google = FakeGoogle(answer)
    with pytest.raises(AiError, match=message) as error:
        google.embed(["a"])
    assert len(google.requests) == 1
    assert KEY not in str(error.value) + capsys.readouterr().out


def test_without_a_key_nothing_is_sent():
    google = FakeGoogle()
    with pytest.raises(AiError, match="missing"):
        google.embed(["a"], key=" ")
    assert google.requests == []


def test_question_is_marked_as_a_question():
    google = FakeGoogle()
    assert len(google.client().embed_question("Narxi qancha?").vectors) == 1
    [item] = json.loads(google.requests[0].content)["requests"]
    assert item["taskType"] == "QUESTION_ANSWERING"
    assert item["content"]["parts"] == [{"text": "Narxi qancha?"}]


def test_customer_does_not_wait_long_for_a_busy_ai():
    google = FakeGoogle(rate_limit(delay="34s"))
    with pytest.raises(AiError, match="busy"):
        google.client().embed_question("Narxi qancha?")
    assert google.waits == []


TOOL = Tool("search_documents", "Finds passages", {"type": "object"})
CALL = {"functionCall": {"name": "search_documents", "args": {"query": "narx"}, "id": "call_7"}}


def stream(*events) -> httpx2.Response:
    """What Google sends: every event has some parts and the token count until now."""
    lines = []
    for number, (parts, finish) in enumerate(events, 1):
        candidate = {"content": {"parts": parts}, "finishReason": finish}
        usage = {"promptTokenCount": 1000, "candidatesTokenCount": 10 * number}
        lines.append(f"data: {json.dumps({'candidates': [candidate], 'usageMetadata': usage})}")
    return httpx2.Response(200, text="\r\n\r\n".join(lines) + "\r\n\r\n")


def test_chat_gives_the_text_in_pieces_and_hides_thoughts():
    google = FakeGoogle(
        stream(
            ([{"text": "Let me think", "thought": True}, {"text": "22 "}], None),
            ([{"text": "000"}], "STOP"),
        )
    )
    chat = google.client().start_chat("Rules", [TOOL], "Narxi?")
    assert list(chat.stream("must")) == ["22 ", "000"]
    assert chat.tool_calls == []
    # The last count, not the sum: 1000 x $0.30 and 20 x $2.50 per million.
    assert (chat.usage.input_tokens, chat.usage.output_tokens) == (1000, 20)
    assert chat.usage.cost_usd == Decimal("0.00035")
    body = json.loads(google.requests[0].content)
    assert body["toolConfig"]["functionCallingConfig"]["mode"] == "ANY"
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "medium"}
    assert KEY not in str(google.requests[0].url)


def test_earlier_messages_come_first_and_the_roles_alternate():
    google = FakeGoogle(stream(([{"text": "Ok"}], "STOP")))
    earlier = [Turn(True, "6 kg?"), Turn(False, "52 000"), Turn(True, "10 kg?")]
    list(google.client().start_chat("Rules", [TOOL], "Hello?", earlier).stream("must"))
    assert json.loads(google.requests[0].content)["contents"] == [
        {"role": "user", "parts": [{"text": "6 kg?"}]},
        {"role": "model", "parts": [{"text": "52 000"}]},
        {"role": "user", "parts": [{"text": "10 kg?"}, {"text": "Hello?"}]},
    ]


def test_tool_call_goes_back_unchanged_with_its_result():
    call = CALL | {"thoughtSignature": "abc"}
    google = FakeGoogle(
        stream(([call], None), ([{"text": ""}], "STOP")), stream(([{"text": "Ok"}], "STOP"))
    )
    chat = google.client().start_chat("Rules", [TOOL], "Narxi?")
    assert list(chat.stream("must")) == []
    [tool_call] = chat.tool_calls
    assert (tool_call.name, tool_call.args) == ("search_documents", {"query": "narx"})
    chat.add_tool_results([{"passages": []}])
    assert list(chat.stream("never")) == ["Ok"]
    question, model, result = json.loads(google.requests[1].content)["contents"]
    assert model == {"role": "model", "parts": [call, {"text": ""}]}
    answer = {"name": "search_documents", "id": "call_7", "response": {"passages": []}}
    assert result == {"role": "user", "parts": [{"functionResponse": answer}]}


def test_busy_chat_is_tried_again_only_before_the_answer_starts():
    google = FakeGoogle(rate_limit(delay="2s"), stream(([{"text": "Ok"}], "STOP")))
    assert list(google.client().start_chat("", [TOOL], "Hi").stream("may")) == ["Ok"]
    assert google.waits[0] >= 1

    google = FakeGoogle(rate_limit(delay="34s"))
    with pytest.raises(AiBusyError):
        list(google.client().start_chat("", [TOOL], "Hi").stream("may"))
    assert google.waits == []


class BrokenStream(httpx2.SyncByteStream):
    def __iter__(self):
        yield b'data: {"candidates": [{"content": {"parts": [{"text": "22 "}]}}]}\n\n'
        raise httpx2.ReadError("gone")


def test_stream_that_ends_too_early_is_busy_not_complete():
    google = FakeGoogle(stream(([{"text": "22 "}], None)))
    with pytest.raises(AiBusyError, match="middle"):
        list(google.client().start_chat("", [TOOL], "Hi").stream("may"))


def test_very_slow_stream_is_stopped(monkeypatch):
    monkeypatch.setattr(ai, "CHAT_MAX_SECONDS", -1)
    chat = FakeGoogle(stream(([{"text": "22"}], "STOP"))).client().start_chat("", [TOOL], "Hi")
    with pytest.raises(AiBusyError, match="slow"):
        list(chat.stream("may"))
    assert chat.usage.cost_usd > 0


def test_customer_gets_fewer_tries_than_an_upload():
    google = FakeGoogle(*[httpx2.ReadTimeout("slow")] * 9)
    with pytest.raises(AiBusyError):
        list(google.client().start_chat("", [TOOL], "Hi").stream("may"))
    assert len(google.requests) == 2
    assert google.requests[0].extensions["timeout"]["read"] == 20


def test_connection_that_breaks_halfway_still_has_a_cost():
    google = FakeGoogle(httpx2.Response(200, stream=BrokenStream()))
    chat = google.client().start_chat("Rules", [TOOL], "Narxi?")
    pieces = chat.stream("may")
    assert next(pieces) == "22 "
    with pytest.raises(AiBusyError, match="broke"):
        next(pieces)
    assert len(google.requests) == 1
    assert chat.usage.cost_usd > 0


@pytest.mark.parametrize(
    "answer",
    [
        stream(([{"text": "22 0"}], "MAX_TOKENS")),
        stream(([], "SAFETY")),
        httpx2.Response(200, text="data: not json\n\n"),
        httpx2.Response(200, text=""),
    ],
    ids=["cut", "blocked", "no json", "empty"],
)
def test_incomplete_chat_answer_is_an_error(answer):
    chat = FakeGoogle(answer).client().start_chat("", [TOOL], "Hi")
    with pytest.raises(AiError):
        list(chat.stream("may"))
