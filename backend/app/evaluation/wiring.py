"""The one place the rest of the app connects evaluation to itself."""

from collections.abc import Callable
from datetime import datetime
from time import monotonic

from fastapi import FastAPI

from app.core.config import Settings
from app.evaluation.datasets import load_datasets
from app.evaluation.judge import Judge
from app.evaluation.question_sets import QuestionSetService
from app.evaluation.ragas_provider import RagasJudge, ragas_installed
from app.evaluation.repository import EvalStore
from app.evaluation.router import router
from app.evaluation.runner import RunService
from app.evaluation.worker import EvaluationWorker
from app.providers.chroma import VectorStoreServer
from app.providers.embeddings import Embedder
from app.providers.ollama import OllamaServer
from app.providers.reranker import Reranker
from app.services.agent import Agent


def add_evaluation(
    app: FastAPI,
    store: EvalStore | None,
    *,
    settings: Settings,
    vectors: VectorStoreServer,
    embedder: Embedder,
    ollama: OllamaServer,
    clock: Callable[[], datetime],
    judge: Judge | None = None,
    reranker: Reranker | None = None,
) -> EvaluationWorker | None:
    """Add the routes, and a worker when there is somewhere to keep the runs."""
    app.include_router(router)
    if store is None:
        return None
    if judge is None and ragas_installed():
        judge = RagasJudge(settings, ollama, embedder)
    service = RunService(
        store,
        QuestionSetService(
            store,
            load_datasets(),
            folder=settings.data_dir / "evaluation",
            clock=clock,
            max_pages=settings.max_pdf_pages,
        ),
        vectors,
        embedder,
        ollama,
        judge,
        answer_model=settings.answer_model,
        graph_model=settings.graph_model_name,
        graph_seed_min_similarity=settings.graph_seed_min_similarity,
        context_tokens=settings.ollama_context_tokens,
        agent=Agent(
            ollama,
            model=settings.answer_model,
            context_tokens=settings.ollama_context_tokens,
            time_limit_seconds=settings.agent_time_limit_seconds,
            clock=monotonic,
        ),
        max_distance=settings.retrieval_max_distance,
        reranker=reranker,
        min_rerank_score=settings.rerank_min_score,
        clock=clock,
        batch_size=settings.embed_batch_size,
        max_pages=settings.max_pdf_pages,
    )
    worker = EvaluationWorker(service)
    app.state.evaluation_service = service
    app.state.evaluation_worker = worker
    return worker
