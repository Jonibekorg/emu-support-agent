"""Calls to the AI provider. This is the only file that knows we use Google Gemini.

Documentation: https://ai.google.dev/gemini-api/docs/embeddings
"""

import random
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from itertools import batched

import httpx2
from pydantic import SecretStr

from app.db.models import EMBEDDING_SIZE
from app.logs import logger

API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
# Vectors from different models cannot be compared. A new model means new embeddings for all.
EMBEDDING_MODEL = "gemini-embedding-2"
# The paid list price. We use the free tier, but $0 would make the daily budget untestable.
EMBEDDING_USD_PER_MILLION_TOKENS = Decimal("0.20")
# Google accepts up to 100 texts in one call, but our free tier allows 30,000 tokens per minute.
# 50 chunks need about 21,000. It also allows 100 texts per minute and 1,000 per day.
BATCH_SIZE = 50

TIMEOUT_S = 60
MAX_TRIES = 3
MAX_WAIT_S = 60  # The free limits count per minute, so waiting longer does not help.
QUESTION_MAX_WAIT_S = 5  # A customer is waiting: better a quick "busy" than a silent minute.


class AiError(Exception):
    """The AI call failed. The message is safe to show to the admin."""


@dataclass
class EmbeddingBatch:
    """The answer to one call: one vector per text, in the same order, and what it cost."""

    vectors: list[list[float]]
    model: str
    input_tokens: int
    cost_usd: Decimal
    latency_ms: int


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

        This model has no "task type" setting: the text itself says that it is a document.
        A question starts with a task instead, see embed_question.
        """
        for batch in batched(chunks, BATCH_SIZE):
            yield self._embed([f"title: {title} | text: {chunk}" for chunk in batch])

    def embed_question(self, question: str) -> EmbeddingBatch:
        return self._embed([f"task: question answering | query: {question}"], QUESTION_MAX_WAIT_S)

    def _embed(self, texts: list[str], max_wait_s: float = MAX_WAIT_S) -> EmbeddingBatch:
        requests = [
            {
                "model": f"models/{EMBEDDING_MODEL}",
                "content": {"parts": [{"text": text}]},
                # autoTruncate=False: an error is better than silently losing half of a text.
                "embedContentConfig": {
                    "outputDimensionality": EMBEDDING_SIZE,
                    "autoTruncate": False,
                },
            }
            for text in texts
        ]
        response, latency_ms = self._post(
            f"{EMBEDDING_MODEL}:batchEmbedContents", {"requests": requests}, max_wait_s
        )
        try:
            answer = response.json()
            # No normalising: this model already returns vectors of length 1.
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

    def _post(self, path: str, body: dict, max_wait_s: float) -> tuple[httpx2.Response, int]:
        """Returns the answer and its time in ms. Tries again only if waiting can help."""
        if not self._api_key:
            raise AiError("The AI key is missing. Set GEMINI_API_KEY on the server.")
        # The key goes in a header, never in the address: addresses end up in logs.
        headers = {"x-goog-api-key": self._api_key}

        with httpx2.Client(transport=self._transport, timeout=TIMEOUT_S) as client:
            for attempt in range(1, MAX_TRIES + 1):
                started = time.perf_counter()
                try:
                    response = client.post(f"{API_URL}/{path}", json=body, headers=headers)
                except httpx2.TransportError:  # A timeout or a broken connection.
                    response = None
                latency_ms = round((time.perf_counter() - started) * 1000)
                if response is not None and response.status_code == 200:
                    return response, latency_ms

                status = response.status_code if response is not None else None
                fields = {
                    "status": status,
                    "attempt": attempt,
                    "latency_ms": latency_ms,
                    "limits": _limits_hit(response),
                }
                logger.warning("ai_call_failed", extra={"fields": fields})

                wait = _seconds_to_wait(response, attempt)
                if attempt == MAX_TRIES or wait > max_wait_s:
                    break
                self._sleep(wait)
        raise AiError("The AI service is busy or not available. Try again in a few minutes.")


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
