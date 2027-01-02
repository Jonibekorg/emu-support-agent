"""Calls to the AI provider. This is the only file that knows we use Google Gemini.

Documentation: https://ai.google.dev/gemini-api/docs/embeddings and
https://ai.google.dev/gemini-api/docs/text-generation?generate-content=true
"""

import json
import random
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import batched
from typing import Any, Literal

import httpx2
from pydantic import SecretStr

from app.db.models import EMBEDDING_SIZE
from app.logs import logger

API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
# Vectors from different models cannot be compared. A new model means new embeddings for all.
# On 2 January 2027 Google began to refuse gemini-embedding-2 without paid billing (error 403).
EMBEDDING_MODEL = "gemini-embedding-001"
# The paid list price. We use the free tier, but $0 would make the daily budget untestable.
EMBEDDING_USD_PER_MILLION_TOKENS = Decimal("0.15")
# Tested in Uzbek and Russian. The free tier allows 15 calls per minute and 500 per day.
CHAT_MODEL = "gemini-3.5-flash-lite"
CHAT_INPUT_USD_PER_MILLION_TOKENS = Decimal("0.30")
CHAT_OUTPUT_USD_PER_MILLION_TOKENS = Decimal("2.50")
CHAT_MAX_OUTPUT_TOKENS = 8192  # With the hidden thinking, usually 1,000 to 2,000 tokens.
CHAT_MAX_SECONDS = 30
# Without thinking, the model made mistakes when it added up prices. Every call needs the same
# level: after a first call with "minimal", it did not think in the next ones either.
CHAT_THINKING = "medium"
# Google accepts up to 100 texts in one call, but our free tier allows 30,000 tokens per minute.
# 50 chunks need about 21,000. It also allows 100 texts per minute and 1,000 per day.
BATCH_SIZE = 50


@dataclass(frozen=True)
class Patience:
    """How long we wait for the AI service before we give up."""

    timeout_s: float  # For one try.
    tries: int
    max_wait_s: float  # Between two tries.


# The free limits count per minute, so waiting longer than a minute does not help.
UPLOAD = Patience(timeout_s=60, tries=3, max_wait_s=60)
# A customer is waiting: better a quick "busy" than a silent minute.
CUSTOMER = Patience(timeout_s=20, tries=2, max_wait_s=5)


class AiError(Exception):
    """The AI call failed. The message is safe to show to the admin."""


class AiBusyError(AiError):
    """Too many calls or a short problem: the same call can work a minute later."""


@dataclass
class EmbeddingBatch:
    """The answer to one call: one vector per text, in the same order, and what it cost."""

    vectors: list[list[float]]
    model: str
    input_tokens: int
    cost_usd: Decimal
    latency_ms: int


@dataclass
class ChatUsage:
    """What one call to the chat model cost."""

    model: str
    input_tokens: int
    output_tokens: int  # With the hidden "thinking" tokens: Google bills them as output.
    cost_usd: Decimal
    latency_ms: int


@dataclass
class Tool:
    """A function that the model may ask us to run. `parameters` is a JSON schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class Turn:
    """One earlier message of a conversation."""

    from_customer: bool
    text: str


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    id: str | None


class GeminiClient:
    def __init__(
        self,
        api_key: SecretStr,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Tests pass a fake transport and a fake sleep: no internet and no waiting."""
        self._api_key = api_key.get_secret_value().strip()
        self._transport = transport
        self._sleep = sleep

    def embed_document(self, title: str, chunks: list[str]) -> Iterator[EmbeddingBatch]:
        """Gives the batches one by one, so the caller can log the cost of each call at once.

        The task type tells the model that these are documents. A question has another one.
        """
        for batch in batched(chunks, BATCH_SIZE):
            yield self._embed([f"{title}\n{chunk}" for chunk in batch], "RETRIEVAL_DOCUMENT")

    def embed_question(self, question: str) -> EmbeddingBatch:
        return self._embed([question], "QUESTION_ANSWERING", CUSTOMER)

    def start_chat(
        self, system: str, tools: list[Tool], message: str, earlier: Sequence[Turn] = ()
    ) -> "Chat":
        return Chat(self, system, tools, message, earlier)

    def _embed(
        self, texts: list[str], task_type: str, patience: Patience = UPLOAD
    ) -> EmbeddingBatch:
        requests = [
            {
                "model": f"models/{EMBEDDING_MODEL}",
                "content": {"parts": [{"text": text}]},
                # Longer texts are cut silently after 2,048 tokens. Our chunks are far shorter.
                "taskType": task_type,
                "outputDimensionality": EMBEDDING_SIZE,
            }
            for text in texts
        ]
        response, latency_ms = self._post(
            f"{EMBEDDING_MODEL}:batchEmbedContents", {"requests": requests}, patience
        )
        try:
            answer = response.json()
            # No normalising: the search uses the cosine distance, which ignores the length.
            vectors = [embedding["values"] for embedding in answer["embeddings"]]
            tokens = answer.get("usageMetadata", {}).get("promptTokenCount")
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise AiError("The AI service sent an unexpected answer.") from error
        if len(vectors) != len(texts) or any(len(v) != EMBEDDING_SIZE for v in vectors):
            raise AiError("The AI service sent an unexpected answer.")

        # Without a real count, guess high: 1 token per character (EMU pages have about 2
        # characters per token). A call must never look free.
        tokens = tokens or sum(len(text) for text in texts)
        cost = tokens * EMBEDDING_USD_PER_MILLION_TOKENS / 1_000_000
        return EmbeddingBatch(vectors, EMBEDDING_MODEL, tokens, cost, latency_ms)

    def _post(self, path: str, body: dict, patience: Patience) -> tuple[httpx2.Response, int]:
        """Returns the whole answer and its time in ms."""
        with self._connect() as client:
            response, started = self._send(client, path, body, patience)
            return response, _ms_since(started)

    def _connect(self) -> httpx2.Client:
        return httpx2.Client(transport=self._transport)

    def _send(
        self, client: httpx2.Client, path: str, body: dict, patience: Patience, stream: bool = False
    ) -> tuple[httpx2.Response, float]:
        """Returns a good answer and its start time. Tries again only if waiting can help.

        With stream=True the answer is still arriving, and the caller must read and close it.
        """
        if not self._api_key:
            raise AiError("The AI key is missing. Set GEMINI_API_KEY on the server.")
        # The key goes in a header, never in the address: addresses end up in logs.
        headers = {"x-goog-api-key": self._api_key}

        for attempt in range(1, patience.tries + 1):
            started = time.perf_counter()
            try:
                request = client.build_request(
                    "POST",
                    f"{API_URL}/{path}",
                    json=body,
                    headers=headers,
                    timeout=patience.timeout_s,
                )
                response = client.send(request, stream=stream)
                if response.status_code != 200:
                    response.read()  # The details of the error, needed below.
            except httpx2.TransportError:  # A timeout or a broken connection.
                response = None
            if response is not None and response.status_code == 200:
                return response, started

            fields = {
                "status": response.status_code if response is not None else None,
                "attempt": attempt,
                "latency_ms": _ms_since(started),
                "limits": _limits_hit(response),
            }
            logger.warning("ai_call_failed", extra={"fields": fields})

            wait = _seconds_to_wait(response, attempt)
            if attempt == patience.tries or wait > patience.max_wait_s:
                break
            self._sleep(wait)
        raise AiBusyError("The AI service is busy or not available. Try again in a few minutes.")


class Chat:
    """One conversation with the chat model. Our agent runs the tools, not Google.

    Read all of stream(). Then `tool_calls` says what the model wants, and `usage` what it cost.
    """

    def __init__(
        self,
        client: GeminiClient,
        system: str,
        tools: list[Tool],
        message: str,
        earlier: Sequence[Turn] = (),
    ) -> None:
        self._client = client
        self._system = system
        self._tools = tools
        self._contents: list[dict] = []
        for turn in (*earlier, Turn(True, message)):
            role = "user" if turn.from_customer else "model"
            # After a failed answer there are two questions in a row. They become one turn,
            # because the model expects question and answer to alternate.
            if not self._contents or self._contents[-1]["role"] != role:
                self._contents.append({"role": role, "parts": []})
            self._contents[-1]["parts"].append({"text": turn.text})
        self.tool_calls: list[ToolCall] = []
        self.usage: ChatUsage | None = None

    def stream(self, tool_use: Literal["must", "may", "never"]) -> Iterator[str]:
        """Makes one call and gives the text piece by piece, as the model writes it.

        In real tests the model sometimes called a tool after "never" too, instead of writing.
        """
        self.tool_calls = []
        self.usage = None
        mode = {"must": "ANY", "may": "AUTO", "never": "NONE"}[tool_use]
        declarations = [
            {"name": tool.name, "description": tool.description, "parameters": tool.parameters}
            for tool in self._tools
        ]
        body = {
            "systemInstruction": {"parts": [{"text": self._system}]},
            "contents": self._contents,
            "tools": [{"functionDeclarations": declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": mode}},
            "generationConfig": {
                "maxOutputTokens": CHAT_MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingLevel": CHAT_THINKING},
            },
        }
        path = f"{CHAT_MODEL}:streamGenerateContent?alt=sse"
        parts: list[dict] = []
        reported: dict = {}
        finish_reason = None

        with self._client._connect() as client:
            response, started = self._client._send(client, path, body, CUSTOMER, stream=True)
            try:
                for line in response.iter_lines():
                    # The timeout only counts silence. In a real test the answer came in tiny
                    # pieces for two minutes, so the whole call needs a limit too.
                    if time.perf_counter() - started > CHAT_MAX_SECONDS:
                        raise AiBusyError("The AI service is too slow.")
                    if not line.startswith("data:"):
                        continue
                    event = json.loads(line.removeprefix("data:"))
                    # Every event has the total until now, so the last one counts, not the sum.
                    reported = event.get("usageMetadata") or reported
                    for candidate in event.get("candidates", [])[:1]:
                        finish_reason = candidate.get("finishReason") or finish_reason
                        for part in candidate.get("content", {}).get("parts", []):
                            parts.append(part)
                            if part.get("text") and not part.get("thought"):
                                yield part["text"]
            except httpx2.TransportError as error:
                raise AiBusyError("The connection to the AI service broke.") from error
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                raise AiError("The AI service sent an unexpected answer.") from error
            finally:
                # Also when the customer closed the page: the call has still cost money.
                response.close()
                self.usage = _chat_usage(reported, body, parts, _ms_since(started))

        if finish_reason is None:  # Seen in a real test: the stream just ends in the middle.
            raise AiBusyError("The AI service stopped in the middle of the answer.")
        if finish_reason != "STOP" or not parts:
            fields = {"finish_reason": finish_reason, "parts": len(parts)}
            logger.warning("ai_answer_incomplete", extra={"fields": fields})
            raise AiError("The AI service sent an incomplete answer.")
        # The parts go back exactly as they came. They hold a "thought signature", and Google
        # refuses the next call without it.
        self._contents.append({"role": "model", "parts": parts})
        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        self.tool_calls = [
            ToolCall(call.get("name", ""), call.get("args") or {}, call.get("id")) for call in calls
        ]

    def add_tool_results(self, results: list[dict[str, Any]]) -> None:
        """One result for every tool call, in the same order."""
        parts = []
        for call, result in zip(self.tool_calls, results, strict=True):
            answer = {"name": call.name, "response": result}
            if call.id:
                answer["id"] = call.id
            parts.append({"functionResponse": answer})
        self._contents.append({"role": "user", "parts": parts})


def _chat_usage(reported: dict, body: dict, parts: list[dict], latency_ms: int) -> ChatUsage:
    # Without a real count, guess high: 1 token per character. A call must never look free.
    input_tokens = reported.get("promptTokenCount") or len(json.dumps(body, ensure_ascii=False))
    output_tokens = reported.get("candidatesTokenCount", 0) + reported.get("thoughtsTokenCount", 0)
    output_tokens = output_tokens or sum(len(part.get("text", "")) for part in parts)
    cost = (
        input_tokens * CHAT_INPUT_USD_PER_MILLION_TOKENS
        + output_tokens * CHAT_OUTPUT_USD_PER_MILLION_TOKENS
    ) / 1_000_000
    return ChatUsage(CHAT_MODEL, input_tokens, output_tokens, cost, latency_ms)


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _seconds_to_wait(response: httpx2.Response | None, attempt: int) -> float:
    """Raises AiError when trying again cannot help."""
    # 1 s, then 2 s, plus a random part so that many clients do not come back together.
    wait = 2 ** (attempt - 1) + random.random()
    if response is None or response.status_code >= 500:
        return wait
    if response.status_code != 429:
        # 400, 401 or 403: a wrong key or a wrong request stays wrong.
        raise AiError("The AI service refused the request. Check GEMINI_API_KEY.")
    if any("PerDay" in limit for limit in _limits_hit(response)):
        raise AiError("The daily limit of the AI service is used up. Try again tomorrow.")
    return max(wait, _google_retry_delay(response))


def _limits_hit(response: httpx2.Response | None) -> list[str]:
    """The names of the limits in a 429 answer: requests or tokens, per minute or per day."""
    return re.findall(r'"quotaId":\s*"(\w[\w-]*)"', response.text) if response is not None else []


def _google_retry_delay(response: httpx2.Response) -> float:
    """A 429 answer often says how long to wait: {"retryDelay": "34s"}."""
    try:
        for detail in response.json()["error"]["details"]:
            if "retryDelay" in detail:
                return float(detail["retryDelay"].removesuffix("s"))
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return 0
