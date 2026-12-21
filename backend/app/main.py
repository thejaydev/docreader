import logging
from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import RateLimiters
from app.api.error_handlers import register_error_handlers
from app.api.v1.router import api_router
from app.constants.documents import MULTIPART_OVERHEAD_BYTES
from app.core.config import Settings, load_settings
from app.core.lifespan import Worker, build_lifespan
from app.core.logging import configure_logging
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import AccessTokenCodec, PasswordHasher
from app.db.database import Database, DatabaseServer
from app.evaluation.judge import Judge
from app.evaluation.repository import EvalStore, SqlEvalStore
from app.evaluation.wiring import add_evaluation
from app.middleware.request_limits import RequestSizeLimitMiddleware
from app.middleware.request_logging import RequestLoggingMiddleware
from app.middleware.trace_id import TraceIdMiddleware
from app.providers.chroma import ChromaStore, VectorStoreServer
from app.providers.email import EmailSender, SmtpEmailSender
from app.providers.embeddings import Embedder, LazyEmbedder, load_embedding_provider
from app.providers.ollama import OllamaClient, OllamaServer
from app.providers.reranker import (
    LazyReranker,
    Reranker,
    load_reranker,
    rerank_model_cached,
)
from app.repositories.protocols import UnitOfWorkFactory
from app.services.agent import Agent
from app.services.agent_service import AgentService
from app.services.auth import AuthService
from app.services.chats import ChatService
from app.services.documents import DocumentService
from app.services.graph_build import GraphBuildService
from app.services.graph_search import GraphSearchService
from app.services.ingestion import IngestionService
from app.services.mail_health import MailHealth
from app.services.messages import MessageService
from app.services.password_reset import PasswordResetMailer, PasswordResetService
from app.services.projects import ProjectDefaults, ProjectService
from app.services.registration import RegistrationService, VerificationCodeMailer
from app.services.search import SearchService
from app.services.stats import StatsService
from app.services.storage import DocumentFiles
from app.services.strategies import StrategyCatalog
from app.services.users import UserService
from app.workers.answer_recovery import AnswerRecovery
from app.workers.job_runner import JobRunner

RATE_WINDOW_SECONDS = 60
CORS_METHODS = ["GET", "POST", "PATCH", "DELETE", "OPTIONS"]
CORS_REQUEST_HEADERS = ["Authorization", "Content-Type", "X-Trace-Id"]
CORS_RESPONSE_HEADERS = ["X-Trace-Id", "Retry-After"]
CORS_PREFLIGHT_CACHE_SECONDS = 600


def _downloaded_reranker(settings: Settings) -> Reranker | None:
    """The configured reranker, if it is on disk; it is loaded at its first use."""
    name, cache = settings.rerank_model, settings.embedding_cache_dir
    if not name:
        return None
    if not rerank_model_cached(name, cache):
        logging.getLogger(__name__).warning("rerank_model_not_downloaded", extra={"model": name})
        return None
    return LazyReranker(name, lambda: load_reranker(name, cache, settings.embedding_device))


def create_app(
    settings: Settings | None = None,
    ollama: OllamaServer | None = None,
    database: DatabaseServer | None = None,
    vector_store: VectorStoreServer | None = None,
    auth_unit_of_work: UnitOfWorkFactory | None = None,
    password_hasher: PasswordHasher | None = None,
    clock: Callable[[], datetime] | None = None,
    email_sender: EmailSender | None = None,
    embedder: Embedder | None = None,
    evaluation_store: EvalStore | None = None,
    evaluation_judge: Judge | None = None,
    reranker: Reranker | None = None,
) -> FastAPI:
    """Build the API; run with `uvicorn app.main:create_app --factory`."""
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    ollama = ollama or OllamaClient(
        base_url=str(settings.ollama_base_url), timeout_seconds=settings.ollama_timeout_seconds
    )
    database_server: DatabaseServer = database or Database(settings.database_url.get_secret_value())
    vector_store = vector_store or ChromaStore(settings.chroma_dir)
    clock = clock or (lambda: datetime.now(UTC))
    hasher = password_hasher or PasswordHasher()
    unit_of_work = auth_unit_of_work or database_server.unit_of_work

    embedder = embedder or LazyEmbedder(
        settings.embedding_model,
        lambda: load_embedding_provider(
            settings.embedding_model, settings.embedding_cache_dir, settings.embedding_device
        ),
    )
    reranker = reranker or _downloaded_reranker(settings)
    strategies = StrategyCatalog(has_reranker=reranker is not None)
    defaults = ProjectDefaults(
        chunk_size=settings.default_chunk_size,
        chunk_overlap=settings.default_chunk_overlap,
        top_k=settings.default_top_k,
        temperature=settings.default_temperature,
    )
    files = DocumentFiles(settings.data_dir)
    graph_model = settings.graph_model_name
    graph_builds = GraphBuildService(
        unit_of_work,
        vector_store,
        ollama,
        model=graph_model,
        embedding_model=embedder.model_name,
        context_tokens=settings.ollama_context_tokens,
        clock=clock,
    )
    job_runner = JobRunner(
        IngestionService(
            unit_of_work,
            files,
            vector_store,
            embedder,
            batch_size=settings.embed_batch_size,
            max_pages=settings.max_pdf_pages,
            clock=clock,
        ),
        graph_builds,
    )

    search_service = SearchService(unit_of_work, vector_store, embedder, reranker)
    agent_service = AgentService(
        Agent(
            ollama,
            model=settings.answer_model,
            context_tokens=settings.ollama_context_tokens,
            time_limit_seconds=settings.agent_time_limit_seconds,
            clock=monotonic,
        ),
        search_service,
        files,
        max_pages=settings.max_pdf_pages,
    )
    graph_search = GraphSearchService(
        unit_of_work, vector_store, embedder, min_similarity=settings.graph_seed_min_similarity
    )
    message_service = MessageService(
        unit_of_work,
        search_service,
        ollama=ollama,
        model=settings.answer_model,
        history_messages=settings.chat_history_messages,
        context_tokens=settings.ollama_context_tokens,
        max_distance=settings.retrieval_max_distance,
        min_rerank_score=settings.rerank_min_score,
        agent=agent_service,
        graph=graph_search,
        graph_model=graph_model,
        clock=clock,
    )

    # Only a real database gets a real store: a test's stand-in must never start a worker on one.
    if evaluation_store is None and isinstance(database_server, Database):
        evaluation_store = SqlEvalStore(database_server.engine)
    workers: list[Worker] = [job_runner, AnswerRecovery(message_service)]

    app = FastAPI(
        title="DocReader API",
        version="0.1.0",
        lifespan=build_lifespan(
            [ollama, database_server, vector_store],
            directories=[settings.data_dir],
            workers=workers,
        ),
    )
    app.state.settings = settings
    app.state.ollama = ollama
    app.state.database = database_server
    app.state.vector_store = vector_store
    auth_service = AuthService(
        settings=settings,
        unit_of_work=unit_of_work,
        hasher=hasher,
        codec=AccessTokenCodec(
            secret=settings.jwt_secret.get_secret_value(),
            ttl_seconds=settings.access_token_minutes * 60,
        ),
        clock=clock,
    )
    app.state.auth_service = auth_service
    sender = email_sender or SmtpEmailSender(settings)
    app.state.mail_health = MailHealth(sender, settings, clock)
    app.state.registration_service = RegistrationService(
        settings=settings,
        unit_of_work=unit_of_work,
        hasher=hasher,
        auth=auth_service,
        clock=clock,
    )
    app.state.verification_mailer = VerificationCodeMailer(sender)
    app.state.user_service = UserService(unit_of_work=unit_of_work, hasher=hasher, clock=clock)
    app.state.project_service = ProjectService(
        unit_of_work=unit_of_work,
        defaults=defaults,
        clock=clock,
        strategies=strategies,
    )
    app.state.job_runner = job_runner
    app.state.document_service = DocumentService(
        unit_of_work=unit_of_work,
        files=files,
        vectors=vector_store,
        defaults=defaults,
        embedding_model=embedder.model_name,
        max_pages=settings.max_pdf_pages,
        max_documents=settings.max_documents_per_user,
        clock=clock,
    )
    app.state.chat_service = ChatService(unit_of_work, clock)
    app.state.search_service = search_service
    app.state.agent_service = agent_service
    app.state.graph_build_service = graph_builds
    app.state.graph_search_service = graph_search
    app.state.stats_service = StatsService(unit_of_work)
    app.state.message_service = message_service
    app.state.password_reset_service = PasswordResetService(
        settings=settings, unit_of_work=unit_of_work, hasher=hasher, clock=clock
    )
    app.state.password_reset_mailer = PasswordResetMailer(sender)
    app.state.limiters = RateLimiters(
        login_by_ip=SlidingWindowLimiter(
            settings.login_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        login_by_email=SlidingWindowLimiter(
            settings.login_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        refresh_by_ip=SlidingWindowLimiter(
            settings.refresh_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        register_by_ip=SlidingWindowLimiter(
            settings.register_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        register_by_email=SlidingWindowLimiter(
            settings.register_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        verify_by_ip=SlidingWindowLimiter(
            settings.verification_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        verify_by_email=SlidingWindowLimiter(
            settings.verification_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        forgot_by_ip=SlidingWindowLimiter(
            settings.forgot_password_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        forgot_by_email=SlidingWindowLimiter(
            settings.forgot_password_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        message_by_user=SlidingWindowLimiter(
            settings.message_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        upload_by_user=SlidingWindowLimiter(
            settings.upload_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        api_by_user=SlidingWindowLimiter(
            settings.api_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
        reset_by_ip=SlidingWindowLimiter(
            settings.reset_password_rate_limit_per_minute, RATE_WINDOW_SECONDS, clock
        ),
    )

    # Added innermost first: trace ID wraps CORS, which wraps logging and the size limit.
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=settings.max_request_bytes,
        path_limits={
            ("POST", path): settings.max_upload_bytes + MULTIPART_OVERHEAD_BYTES
            for path in ("/api/v1/documents", "/api/v1/evaluation/datasets")
        },
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=CORS_METHODS,
        allow_headers=CORS_REQUEST_HEADERS,
        expose_headers=CORS_RESPONSE_HEADERS,
        max_age=CORS_PREFLIGHT_CACHE_SECONDS,
    )
    app.add_middleware(TraceIdMiddleware)

    register_error_handlers(app)
    app.include_router(api_router)
    evaluation_worker = add_evaluation(
        app,
        evaluation_store,
        settings=settings,
        vectors=vector_store,
        embedder=embedder,
        ollama=ollama,
        clock=clock,
        reranker=reranker,
        judge=evaluation_judge,
    )
    if evaluation_worker is not None:
        # Started first and so stopped first, while the database is still open.
        workers.append(evaluation_worker)
    return app
