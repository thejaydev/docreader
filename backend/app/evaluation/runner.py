"""Starts evaluation runs and works through them one question at a time."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from time import perf_counter
from typing import Any

from app.constants.projects import Strategy
from app.core.errors import (
    EmbeddingModelMissingError,
    OllamaUnavailableError,
    RerankingError,
    StrategyUnavailableError,
    VectorStoreUnavailableError,
)
from app.evaluation.citations import check_citations
from app.evaluation.constants import ACTIVE_STATES, MAX_LISTED_RUNS, RunState
from app.evaluation.datasets import Case, Dataset
from app.evaluation.errors import (
    AnswerModelNotAllowedError,
    JudgeUnavailableError,
    RunFinishedError,
    RunNotFoundError,
    SetNotApprovedError,
)
from app.evaluation.graph_runs import GraphEmptyError, RunGraph, build_run_graph
from app.evaluation.judge import METRICS, Judge, JudgeSample
from app.evaluation.models import EvalResult, EvalRun
from app.evaluation.page_metrics import PageScores, score_pages
from app.evaluation.question_sets import QuestionSetService
from app.evaluation.repository import EvalStore
from app.providers.chroma import ChunkRecord, VectorStoreServer
from app.providers.embeddings import Embedder
from app.providers.ollama import OllamaServer, PromptMessage
from app.providers.pdf import read_pages
from app.providers.reranker import Reranker
from app.services.agent import MAX_PAGE_CHARACTERS, Agent, AgentOutcome
from app.services.chunking import split_pages
from app.services.prompts import (
    REFUSAL_ANSWER,
    SYSTEM_PROMPT,
    is_refusal,
    question_with_sources,
)
from app.services.retrieval import nothing_relevant, retrieve
from app.services.search import SearchHit
from app.services.strategies import StrategyCatalog

logger = logging.getLogger(__name__)

# No randomness, so two runs differ only because their settings do.
EVALUATION_TEMPERATURE = 0.0


@dataclass(frozen=True)
class RunScores:
    """Averages over the questions scored so far."""

    scored: int
    precision: float
    recall: float
    f1: float
    hit_rate: float
    mrr: float


@dataclass(frozen=True)
class AnswerScores:
    """Averages over the answers written so far."""

    answered: int
    cited_rate: float
    right_page_rate: float
    mean_seconds: float | None


def average_answers(results: list[EvalResult]) -> AnswerScores | None:
    answered = [r for r in results if r.answer is not None and not r.unanswerable]
    if not answered:
        return None
    count = len(answered)
    # A reply the cut-off gave without the model took no time worth averaging.
    times = [r.seconds for r in answered if r.seconds is not None]
    return AnswerScores(
        answered=count,
        cited_rate=sum(bool(r.cited) for r in answered) / count,
        right_page_rate=sum(bool(r.cited_right_page) for r in answered) / count,
        mean_seconds=sum(times) / len(times) if times else None,
    )


@dataclass(frozen=True)
class MetricAverage:
    """One RAGAS metric over a run; failed scores are counted, never read as zero."""

    name: str
    mean: float | None
    scored: int
    failed: int


def average_ragas(results: list[EvalResult]) -> list[MetricAverage] | None:
    judged = [r.ragas for r in results if r.ragas is not None]
    if not judged:
        return None
    averages = []
    for name in METRICS:
        values = [value for scores in judged if (value := scores.get(name)) is not None]
        mean = sum(values) / len(values) if values else None
        averages.append(MetricAverage(name, mean, len(values), len(judged) - len(values)))
    return averages


@dataclass(frozen=True)
class ScoredRun:
    run: EvalRun
    scores: RunScores | None
    answers: AnswerScores | None
    ragas: list[MetricAverage] | None
    refusals: Refusals | None
    mean_steps: float | None = None


def average(results: list[EvalResult]) -> RunScores | None:
    scored = [
        PageScores(r.precision, r.recall, r.f1, r.hit, r.reciprocal_rank)
        for r in results
        if r.precision is not None
        and r.recall is not None
        and r.f1 is not None
        and r.hit is not None
        and r.reciprocal_rank is not None
    ]
    if not scored:
        return None
    count = len(scored)
    return RunScores(
        scored=count,
        precision=sum(s.precision for s in scored) / count,
        recall=sum(s.recall for s in scored) / count,
        f1=sum(s.f1 for s in scored) / count,
        hit_rate=sum(s.hit for s in scored) / count,
        mrr=sum(s.reciprocal_rank for s in scored) / count,
    )


def average_steps(results: list[EvalResult]) -> float | None:
    taken = [len(r.steps) for r in results if r.steps]
    return sum(taken) / len(taken) if taken else None


@dataclass(frozen=True)
class Refusals:
    """How often the model declined: right for an unanswerable question, wrong otherwise."""

    unanswerable: int
    refused_correctly: int
    answerable: int
    wrongly_refused: int


def count_refusals(results: list[EvalResult]) -> Refusals | None:
    replied = [r for r in results if r.refused is not None]
    if not replied:
        return None
    unanswerable = [r for r in replied if r.unanswerable]
    answerable = [r for r in replied if not r.unanswerable]
    return Refusals(
        unanswerable=len(unanswerable),
        refused_correctly=sum(bool(r.refused) for r in unanswerable),
        answerable=len(answerable),
        wrongly_refused=sum(bool(r.refused) for r in answerable),
    )


class _RunWorkspace:
    """The agent's tools over one evaluation run: a single document, the question set's."""

    def __init__(self, service: RunService, run: EvalRun) -> None:
        self._service = service
        self._run = run

    def search(self, query: str) -> list[SearchHit]:
        return self._service._retrieve(self._run, query, self._service.best_strategy)

    def read_page(self, document: str, page: int) -> SearchHit | None:
        dataset = self._service.sets.get(self._run.dataset_id)
        if document.strip().casefold() != dataset.title.casefold():
            return None
        pages = self._service.pages_of(dataset)
        if not 1 <= page <= len(pages) or not pages[page - 1]:
            return None
        text = pages[page - 1][:MAX_PAGE_CHARACTERS]
        return SearchHit(self._run.id, dataset.title, page, text, None)

    def list_documents(self) -> list[tuple[str, int]]:
        dataset = self._service.sets.get(self._run.dataset_id)
        return [(dataset.title, len(self._service.pages_of(dataset)))]


class RunService:
    def __init__(
        self,
        store: EvalStore,
        sets: QuestionSetService,
        vectors: VectorStoreServer,
        embedder: Embedder,
        ollama: OllamaServer,
        judge: Judge | None,
        *,
        answer_model: str,
        graph_model: str,
        graph_seed_min_similarity: float,
        context_tokens: int,
        max_distance: float | None = None,
        reranker: Reranker | None = None,
        min_rerank_score: float | None = None,
        agent: Agent | None = None,
        clock: Callable[[], datetime],
        batch_size: int,
        max_pages: int,
    ) -> None:
        self._store = store
        self.sets = sets
        self._vectors = vectors
        self._embedder = embedder
        self._ollama = ollama
        self._judge = judge
        self._answer_model = answer_model
        self._graph_model = graph_model
        self._graph_seed_min_similarity = graph_seed_min_similarity
        self._graphs: dict[uuid.UUID, RunGraph] = {}
        self._context_tokens = context_tokens
        self._max_distance = max_distance
        self._reranker = reranker
        self._strategies = StrategyCatalog(has_reranker=reranker is not None)
        self._min_rerank_score = min_rerank_score
        self._agent = agent
        self._clock = clock
        self._batch_size = batch_size
        self._max_pages = max_pages

    def start(
        self,
        *,
        dataset_id: str,
        chunk_size: int,
        chunk_overlap: int,
        top_k: int,
        with_answers: bool = False,
        with_ragas: bool = False,
        strategy: Strategy = Strategy.SIMPLE,
        answer_model: str | None = None,
    ) -> EvalRun:
        self._strategies.require(strategy)
        chosen_model = self._chosen_answer_model(strategy, answer_model)
        reranks = strategy == Strategy.HYBRID_RERANK and with_answers
        dataset = self.sets.get(dataset_id)
        if not dataset.approved:
            raise SetNotApprovedError()
        judge_model = self._ready_judge().model if with_ragas else None
        run = EvalRun(
            id=uuid.uuid4(),
            dataset_id=dataset.id,
            dataset_hash=dataset.content_hash,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            top_k=top_k,
            strategy=strategy.value,
            embedding_model=self._embedder.model_name,
            state=RunState.QUEUED.value,
            with_answers=with_answers,
            # The agent checks its own drafts, and a graph has no distance to cut off at.
            max_distance=(
                self._max_distance
                if with_answers and strategy not in (Strategy.AGENTIC, Strategy.GRAPH)
                else None
            ),
            min_rerank_score=self._min_rerank_score if reranks else None,
            answer_model=chosen_model if with_answers else None,
            with_ragas=with_ragas,
            judge_model=judge_model,
            judged_cases=0,
            total_cases=len(dataset.cases),
            completed_cases=0,
            created_at=self._clock(),
        )
        self._store.add_run(run)
        return run

    def _chosen_answer_model(self, strategy: Strategy, requested: str | None) -> str:
        """The requested model if this server uses it; as in chat, Graph RAG defaults to its own."""
        if requested is None:
            return self._graph_model if strategy == Strategy.GRAPH else self._answer_model
        if requested not in (self._answer_model, self._graph_model):
            raise AnswerModelNotAllowedError(f"Model {requested} is not configured for answers.")
        return requested

    def list_runs(self) -> list[ScoredRun]:
        return [self._scored(run) for run in self._store.list_runs(MAX_LISTED_RUNS)]

    def get(self, run_id: uuid.UUID) -> ScoredRun:
        return self._scored(self._run(run_id))

    def _scored(self, run: EvalRun) -> ScoredRun:
        results = self._store.results_of(run.id)
        return ScoredRun(
            run,
            average(results),
            average_answers(results),
            average_ragas(results),
            count_refusals(results),
            average_steps(results),
        )

    def _ready_judge(self) -> Judge:
        if self._judge is None or not self._judge.ready():
            raise JudgeUnavailableError()
        return self._judge

    def results(self, run_id: uuid.UUID) -> list[EvalResult]:
        return self._store.results_of(run_id)

    def result(self, run_id: uuid.UUID, case_id: str) -> EvalResult:
        for result in self._store.results_of(run_id):
            if result.case_id == case_id:
                return result
        raise RunNotFoundError(f"No result {case_id} in run {run_id}.")

    def cancel(self, run_id: uuid.UUID) -> ScoredRun:
        run = self._run(run_id)
        if run.state not in ACTIVE_STATES:
            raise RunFinishedError(f"Run {run_id} is {run.state}.")
        self._finish(run, RunState.CANCELLED)
        return self.get(run_id)

    def recover(self) -> None:
        """Fail runs a previous process left half done; queued ones are picked up again."""
        for run in self._store.runs_in(RunState.RUNNING):
            self._remove_passages(run.id)
            self._finish(run, RunState.FAILED, "interrupted")

    def run_next(self) -> bool:
        """Work through the queued run, if there is one."""
        queued = self._store.runs_in(RunState.QUEUED)
        if not queued:
            return False
        run = queued[0]
        run.state = RunState.RUNNING.value
        self._store.save_run(run)
        try:
            self._execute(run)
        except EmbeddingModelMissingError:
            self._finish(run, RunState.FAILED, "embedding_unavailable")
        except VectorStoreUnavailableError, RerankingError:
            self._finish(run, RunState.FAILED, "search_unavailable")
        except StrategyUnavailableError:
            self._finish(run, RunState.FAILED, "strategy_unavailable")
        except GraphEmptyError:
            self._finish(run, RunState.FAILED, "graph_empty")
        except OllamaUnavailableError, JudgeUnavailableError:
            self._finish(run, RunState.FAILED, "model_unavailable")
        except Exception as error:  # the worker boundary: the run must not stay running
            logger.error(
                "evaluation_failed",
                extra={"run_id": str(run.id), "exception_type": type(error).__name__},
            )
            self._finish(run, RunState.FAILED, "evaluation_failed")
        finally:
            self._remove_passages(run.id)
        return True

    def _execute(self, run: EvalRun) -> None:
        dataset = self.sets.get(run.dataset_id)
        self._index(run, dataset)
        for position, case in enumerate(dataset.cases):
            if self._run(run.id).state == RunState.CANCELLED:
                return
            self._store.add_result(self._score(run, position, case))
            if self._run(run.id).state == RunState.CANCELLED:
                return
            run.completed_cases = position + 1
            self._store.save_run(run)
        if run.with_ragas and not self._judge_answers(run):
            return
        self._finish(run, RunState.COMPLETED)

    def _judge_answers(self, run: EvalRun) -> bool:
        """Score after all answers are written, so the two models aren't swapped every question.

        Returns False if the run was cancelled.
        """
        judge = self._ready_judge()
        for position, result in enumerate(self._store.results_of(run.id)):
            if self._run(run.id).state == RunState.CANCELLED:
                return False
            if not result.unanswerable:
                result.ragas = judge.score(
                    JudgeSample(
                        question=result.question,
                        answer=result.answer or "",
                        reference=result.reference,
                        contexts=[passage["text"] for passage in result.retrieved],
                    )
                )
            self._store.save_result(result)
            if self._run(run.id).state == RunState.CANCELLED:
                return False
            run.judged_cases = position + 1
            self._store.save_run(run)
        return True

    @property
    def best_strategy(self) -> Strategy:
        return Strategy.HYBRID_RERANK if self._reranker else Strategy.HYBRID

    def pages_of(self, dataset: Dataset) -> list[str]:
        return read_pages(dataset.pdf_path.read_bytes(), self._max_pages)

    def _index(self, run: EvalRun, dataset: Dataset) -> None:
        # The run's id stands in for an index version, so no user's search can reach these.
        pages = self.pages_of(dataset)
        chunks = split_pages(pages, run.chunk_size, run.chunk_overlap)
        for start in range(0, len(chunks), self._batch_size):
            batch = chunks[start : start + self._batch_size]
            embeddings = self._embedder.embed([chunk.text for chunk in batch])
            self._vectors.upsert(
                [
                    ChunkRecord(
                        version_id=run.id,
                        page=chunk.page,
                        index=chunk.index,
                        text=chunk.text,
                        embedding=embedding,
                    )
                    for chunk, embedding in zip(batch, embeddings, strict=True)
                ]
            )
        if run.strategy == Strategy.GRAPH:
            self._graphs[run.id] = build_run_graph(
                run_id=run.id,
                title=dataset.title,
                chunks=chunks,
                ollama=self._ollama,
                model=self._graph_model,
                context_tokens=self._context_tokens,
            )

    def _score(self, run: EvalRun, position: int, case: Case) -> EvalResult:
        steps: list[dict[str, Any]] = []
        outcome: AgentOutcome | None = None
        started = perf_counter()
        if run.strategy == Strategy.AGENTIC:
            outcome = self._gather(run, case.question, steps)
            matches = outcome.evidence
        else:
            matches = self._retrieve(run, case.question, Strategy(run.strategy))
        worked = perf_counter() - started
        pages = [match.page for match in matches]
        scores = None if case.unanswerable else score_pages(pages, case.reference_pages)
        result = EvalResult(
            run_id=run.id,
            case_id=case.id,
            position=position,
            question=case.question,
            reference=case.reference,
            reference_pages=case.reference_pages,
            retrieved=[
                {
                    "page": m.page,
                    "distance": m.distance,
                    "text": m.text,
                    "semantic_rank": m.semantic_rank,
                    "keyword_rank": m.keyword_rank,
                    "rerank_score": m.rerank_score,
                }
                for m in matches
            ],
            unanswerable=case.unanswerable,
            steps=steps,
            precision=None if scores is None else scores.precision,
            recall=None if scores is None else scores.recall,
            f1=None if scores is None else scores.f1,
            hit=None if scores is None else scores.hit,
            reciprocal_rank=None if scores is None else scores.reciprocal_rank,
        )
        if run.with_answers:
            if outcome is not None:
                self._keep(result, outcome.answer, outcome.hits)
                result.seconds = worked
            elif (run.strategy == Strategy.GRAPH and not matches) or nothing_relevant(
                matches, run.max_distance, run.min_rerank_score
            ):
                # As in chat: nothing is close enough, so the model is not asked.
                result.answer, result.cited_pages, result.citations_valid = REFUSAL_ANSWER, [], True
            else:
                self._answer(result, case.question, matches, run.answer_model or self._answer_model)
            result.refused = is_refusal(result.answer or "")
        return result

    def _retrieve(self, run: EvalRun, query: str, strategy: Strategy) -> list[SearchHit]:
        """Search the run's own passages, shaped like the chat's search results."""
        if strategy == Strategy.GRAPH:
            return self._graphs[run.id].passages_for(
                query, self._embedder, min_similarity=self._graph_seed_min_similarity
            )
        (vector,) = self._embedder.embed([query])
        matches = retrieve(
            self._vectors,
            vector=vector,
            query=query,
            version_ids=[run.id],
            strategy=strategy,
            top_k=run.top_k,
            reranker=self._reranker,
        )
        title = self.sets.get(run.dataset_id).title
        return [
            SearchHit(
                document_id=run.id,
                document_name=title,
                page=m.page,
                text=m.text,
                distance=m.distance,
                semantic_rank=m.semantic_rank,
                keyword_rank=m.keyword_rank,
                rerank_score=m.rerank_score,
            )
            for m in matches
        ]

    def _gather(self, run: EvalRun, question: str, steps: list[dict[str, Any]]) -> AgentOutcome:
        """Let the agent work on the run's passages, as it would on a project."""
        if self._agent is None:
            raise StrategyUnavailableError("No agent is set up.")
        work = self._agent.run(question, _RunWorkspace(self, run))
        while True:
            try:
                steps.append(asdict(next(work)))
            except StopIteration as done:
                outcome: AgentOutcome = done.value
                return outcome

    def _answer(
        self, result: EvalResult, question: str, hits: list[SearchHit], answer_model: str
    ) -> None:
        """Ask the chat model with the same instructions and source layout the chat uses."""
        messages = [
            PromptMessage(role="system", content=SYSTEM_PROMPT),
            PromptMessage(role="user", content=question_with_sources(question, hits)),
        ]
        started = perf_counter()
        answer = "".join(
            self._ollama.chat_stream(
                answer_model,
                messages,
                temperature=EVALUATION_TEMPERATURE,
                context_tokens=self._context_tokens,
            )
        )
        result.seconds = perf_counter() - started
        self._keep(result, answer, hits)

    def _keep(self, result: EvalResult, answer: str, hits: list[SearchHit]) -> None:
        check = check_citations(answer, [hit.page for hit in hits])
        result.answer = answer
        result.cited_pages = check.cited_pages
        result.citations_valid = check.all_valid

    def _run(self, run_id: uuid.UUID) -> EvalRun:
        run = self._store.get_run(run_id)
        if run is None:
            raise RunNotFoundError(f"No run {run_id}.")
        return run

    def _finish(self, run: EvalRun, state: RunState, error_code: str | None = None) -> None:
        run.state = state.value
        run.error_code = error_code
        run.finished_at = self._clock()
        self._store.save_run(run)

    def _remove_passages(self, run_id: uuid.UUID) -> None:
        self._graphs.pop(run_id, None)
        try:
            self._vectors.delete_versions([run_id])
        except VectorStoreUnavailableError:
            logger.error("evaluation_chunks_not_removed", extra={"run_id": str(run_id)})
