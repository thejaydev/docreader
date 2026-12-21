"""RAGAS scoring with local models only. No other module imports RAGAS."""

import asyncio
import importlib.util
import logging
import math
import os
from typing import Any

from app.core.config import Settings
from app.core.errors import OllamaUnavailableError
from app.evaluation.judge import METRICS, JudgeSample
from app.providers.embeddings import Embedder
from app.providers.ollama import OllamaServer

logger = logging.getLogger(__name__)

JUDGE_MAX_TOKENS = 2048


def ragas_installed() -> bool:
    return importlib.util.find_spec("ragas") is not None


class RagasJudge:
    def __init__(self, settings: Settings, ollama: OllamaServer, embedder: Embedder) -> None:
        self.model = settings.judge_model
        self._url = str(settings.ollama_base_url).rstrip("/") + "/v1"
        self._timeout = settings.ollama_timeout_seconds
        self._ollama = ollama
        self._embedder = embedder

    def ready(self) -> bool:
        try:
            return self.model in self._ollama.list_installed_models()
        except OllamaUnavailableError:
            return False

    def score(self, sample: JudgeSample) -> dict[str, float | None]:
        return asyncio.run(self._score(sample))

    async def _score(self, sample: JudgeSample) -> dict[str, float | None]:
        # Set before RAGAS is imported: it must not report usage anywhere.
        os.environ["RAGAS_DO_NOT_TRACK"] = "true"
        from openai import APIConnectionError, APITimeoutError, AsyncOpenAI
        from ragas.llms import llm_factory

        # The address is always given, so nothing can fall back to a hosted service.
        async with AsyncOpenAI(
            base_url=self._url, api_key="ollama", timeout=self._timeout, max_retries=0
        ) as client:
            llm = llm_factory(
                self.model,
                provider="openai",
                client=client,
                temperature=0,
                max_tokens=JUDGE_MAX_TOKENS,
            )
            scores: dict[str, float | None] = {}
            # One at a time: a single local model answers them all.
            for name, call in self._metrics(llm, sample).items():
                try:
                    value = float((await call()).value)
                    scores[name] = None if math.isnan(value) else min(max(value, 0.0), 1.0)
                except Exception as error:  # one bad reply must not lose the other scores
                    cause: BaseException | None = error
                    while cause is not None:
                        unreachable = isinstance(cause, APIConnectionError)
                        if unreachable and not isinstance(cause, APITimeoutError):
                            raise OllamaUnavailableError(
                                "The judge model is unreachable."
                            ) from error
                        cause = cause.__cause__ or cause.__context__
                    logger.warning(
                        "judge_score_failed",
                        extra={"metric": name, "exception_type": type(error).__name__},
                    )
                    scores[name] = None
        return scores

    def _metrics(self, llm: Any, sample: JudgeSample) -> dict[str, Any]:
        from ragas.embeddings.base import BaseRagasEmbedding
        from ragas.metrics import collections as ragas

        embedder = self._embedder

        class LocalEmbeddings(BaseRagasEmbedding):
            def embed_text(self, text: str, **kwargs: Any) -> list[float]:
                return list(embedder.embed([text])[0])

            async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
                return self.embed_text(text)

        embeddings = LocalEmbeddings()
        question, answer = sample.question, sample.answer
        reference, contexts = sample.reference, sample.contexts
        calls = {
            "context_precision": lambda: ragas.ContextPrecision(llm=llm).ascore(
                user_input=question, reference=reference, retrieved_contexts=contexts
            ),
            "context_recall": lambda: ragas.ContextRecall(llm=llm).ascore(
                user_input=question, retrieved_contexts=contexts, reference=reference
            ),
            "context_entity_recall": lambda: ragas.ContextEntityRecall(llm=llm).ascore(
                reference=reference, retrieved_contexts=contexts
            ),
            "noise_sensitivity": lambda: ragas.NoiseSensitivity(llm=llm).ascore(
                user_input=question,
                response=answer,
                reference=reference,
                retrieved_contexts=contexts,
            ),
            "faithfulness": lambda: ragas.Faithfulness(llm=llm).ascore(
                user_input=question, response=answer, retrieved_contexts=contexts
            ),
            "response_relevancy": lambda: ragas.AnswerRelevancy(
                llm=llm, embeddings=embeddings
            ).ascore(user_input=question, response=answer),
            "answer_correctness": lambda: ragas.AnswerCorrectness(
                llm=llm, embeddings=embeddings
            ).ascore(user_input=question, response=answer, reference=reference),
        }
        return {name: calls[name] for name in METRICS}
