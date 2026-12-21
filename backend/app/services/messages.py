import logging
import uuid
from collections.abc import Callable, Generator
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from app.constants.chats import (
    AUTO_TITLE_LENGTH,
    DEFAULT_CHAT_TITLE,
    SMALL_TALK_PHRASES,
    SOURCE_EXCERPT_LENGTH,
    MessageRole,
    MessageStatus,
)
from app.constants.projects import Strategy
from app.core.errors import (
    ChatNotFoundError,
    GraphNotReadyError,
    OllamaUnavailableError,
    SearchUnavailableError,
    StrategyUnavailableError,
)
from app.db.models import ChatMessage, ChatSession
from app.providers.ollama import OllamaServer, PromptMessage
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.agent import AgentOutcome
from app.services.agent_service import AgentService
from app.services.cursors import decode_cursor, encode_cursor
from app.services.graph_search import GraphSearchService
from app.services.prompts import (
    REFUSAL_ANSWER,
    SMALL_TALK_PROMPT,
    SYSTEM_PROMPT,
    TITLE_PROMPT,
    clean_title,
    question_with_sources,
)
from app.services.retrieval import nothing_relevant
from app.services.search import SearchHit, SearchService

logger = logging.getLogger(__name__)

NO_GRAPH_MATCH_ANSWER = "Nothing in this project's graph matches that question."
NO_SOURCES_ANSWER = (
    "There is nothing to search yet. Add a source to this project and wait until it is ready."
)
ERROR_MESSAGES = {
    "model_unavailable": "The local model is not responding. Check that Ollama is running.",
    "search_unavailable": "Search is not available right now.",
    "answer_failed": "The answer could not be finished.",
    "graph_not_ready": "This project has no graph yet. Build it from the Sources tab first.",
    "strategy_unavailable": "This project's retrieval strategy is not available on this server.",
}
# A model that ignores the instruction is cut off rather than waited for.
TITLE_REPLY_LIMIT = 200
HISTORY_STATUSES = (MessageStatus.COMPLETE, MessageStatus.STOPPED)


@dataclass(frozen=True)
class Exchange:
    """A saved question and the empty answer waiting to be written."""

    owner_id: uuid.UUID
    project_id: uuid.UUID
    question: ChatMessage
    answer: ChatMessage
    history: list[PromptMessage]
    # The stand-in title to replace with a written one, when this question named the chat.
    stand_in_title: str | None
    strategy: Strategy


@dataclass(frozen=True)
class StreamEvent:
    name: str
    message: ChatMessage | None = None
    sources: list[dict[str, Any]] | None = None
    text: str = ""
    error_code: str = ""
    step: dict[str, Any] | None = None


class MessageService:
    """Questions and answers of a chat. One answer is written at a time."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        search: SearchService,
        *,
        ollama: OllamaServer,
        model: str,
        history_messages: int,
        context_tokens: int,
        max_distance: float | None,
        clock: Callable[[], datetime],
        min_rerank_score: float | None = None,
        agent: AgentService | None = None,
        graph: GraphSearchService | None = None,
        graph_model: str | None = None,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._search = search
        self._ollama = ollama
        self._model = model
        self._history_messages = history_messages
        self._context_tokens = context_tokens
        self._max_distance = max_distance
        self._min_rerank_score = min_rerank_score
        self._agent = agent
        self._graph = graph
        self._graph_model = graph_model or model
        self._clock = clock

    def list_messages(
        self, *, owner_id: uuid.UUID, chat_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[ChatMessage], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            _owned(uow, owner_id, chat_id)
            rows = uow.messages.list_newest_first(chat_id, limit + 1, after)
        page = rows[:limit]
        more = len(rows) > limit
        return page, encode_cursor(page[-1].created_at, page[-1].id) if more else None

    def ask(self, *, owner_id: uuid.UUID, chat_id: uuid.UUID, content: str) -> Exchange:
        """Save the question and reserve the answer; fails while another answer is being written."""
        now = self._clock()
        with self._unit_of_work() as uow:
            chat = _owned(uow, owner_id, chat_id)
            earlier = uow.messages.list_newest_first(chat_id, self._history_messages, None)
            question = _message(chat.id, MessageRole.USER, MessageStatus.COMPLETE, content, now)
            # A microsecond later, so the answer always sorts after its question.
            answer = _message(
                chat.id,
                MessageRole.ASSISTANT,
                MessageStatus.STREAMING,
                "",
                now + timedelta(microseconds=1),
            )
            uow.messages.add(question)
            uow.messages.add(answer)
            stand_in_title = None
            # A greeting does not say what the chat is about, so a later question names it.
            if chat.title == DEFAULT_CHAT_TITLE and not is_small_talk(content):
                stand_in_title = " ".join(content.split())[:AUTO_TITLE_LENGTH].strip()
                chat.title = stand_in_title
            chat.updated_at = now
            project_id = chat.project_id
            strategy = _project_strategy(uow, owner_id, chat)
            answer.strategy = strategy.value
            uow.commit()
        history = [
            PromptMessage(role=m.role, content=m.content)
            for m in reversed(earlier)
            if m.status in HISTORY_STATUSES and m.content
        ]
        return Exchange(owner_id, project_id, question, answer, history, stand_in_title, strategy)

    def answer(self, exchange: Exchange) -> Generator[StreamEvent]:
        """Search, then write the answer piece by piece. Closing early keeps what was written."""
        written: list[str] = []
        status, error_code = MessageStatus.STOPPED, None
        sources: list[dict[str, Any]] = []
        steps: list[dict[str, Any]] = []
        try:
            yield StreamEvent("question", message=exchange.question)
            if self._agent and self._uses_agent(self._agent, exchange):
                status = yield from self._agent_reply(
                    self._agent, exchange, written, sources, steps
                )
            else:
                status = yield from self._search_reply(exchange, written, sources)
        except OllamaUnavailableError:
            status, error_code = MessageStatus.FAILED, "model_unavailable"
        except GraphNotReadyError:
            status, error_code = MessageStatus.FAILED, "graph_not_ready"
        except SearchUnavailableError:
            status, error_code = MessageStatus.FAILED, "search_unavailable"
        except StrategyUnavailableError:
            status, error_code = MessageStatus.FAILED, "strategy_unavailable"
        except Exception as error:
            status, error_code = MessageStatus.FAILED, "answer_failed"
            logger.error(
                "answer_failed",
                extra={
                    "message_id": str(exchange.answer.id),
                    "exception_type": type(error).__name__,
                },
            )
        finally:
            saved = self._finish(
                exchange.answer.id, "".join(written), status, error_code, sources, steps
            )
        if status == MessageStatus.COMPLETE and exchange.stand_in_title:
            self._write_title(exchange)
        if error_code:
            yield StreamEvent("error", message=saved, error_code=error_code)
        else:
            yield StreamEvent("done", message=saved)

    def _uses_agent(self, agent: AgentService, exchange: Exchange) -> bool:
        """A greeting needs no search, and an empty project has nothing for the agent to do."""
        return (
            exchange.strategy == Strategy.AGENTIC
            and not is_small_talk(exchange.question.content)
            and agent.has_sources(exchange.owner_id, exchange.project_id)
        )

    def _search_reply(
        self, exchange: Exchange, written: list[str], sources: list[dict[str, Any]]
    ) -> Generator[StreamEvent, None, MessageStatus]:
        """One search, then the answer written piece by piece."""
        small_talk = is_small_talk(exchange.question.content)
        found = self._find_passages(exchange, small_talk)
        if found is None:
            written.append(NO_GRAPH_MATCH_ANSWER)
            yield StreamEvent("sources", sources=sources)
            yield StreamEvent("token", text=NO_GRAPH_MATCH_ANSWER)
            return MessageStatus.COMPLETE
        hits = found
        unrelated = nothing_relevant(hits, self._max_distance, self._min_rerank_score)
        if unrelated:
            hits = []
        sources.extend(_source(number, hit) for number, hit in enumerate(hits, start=1))
        yield StreamEvent("sources", sources=sources)
        if unrelated:
            written.append(REFUSAL_ANSWER)
            yield StreamEvent("token", text=REFUSAL_ANSWER)
            return MessageStatus.COMPLETE
        if not hits and not small_talk:
            written.append(NO_SOURCES_ANSWER)
            yield StreamEvent("token", text=NO_SOURCES_ANSWER)
            return MessageStatus.NO_SOURCES
        for piece in self._generate(exchange, hits):
            written.append(piece)
            yield StreamEvent("token", text=piece)
        return MessageStatus.COMPLETE

    def _find_passages(self, exchange: Exchange, small_talk: bool) -> list[SearchHit] | None:
        """The passages for a question; None when the graph names nothing the question mentions."""
        if small_talk or exchange.strategy == Strategy.AGENTIC:
            return []
        if exchange.strategy == Strategy.GRAPH and self._graph:
            result = self._graph.search(
                owner_id=exchange.owner_id,
                project_id=exchange.project_id,
                question=exchange.question.content,
            )
            return result.hits or None
        return self._search.search(
            owner_id=exchange.owner_id,
            project_id=exchange.project_id,
            query=exchange.question.content,
            strategy=exchange.strategy,
        )

    def _agent_reply(
        self,
        agent: AgentService,
        exchange: Exchange,
        written: list[str],
        sources: list[dict[str, Any]],
        steps: list[dict[str, Any]],
    ) -> Generator[StreamEvent, None, MessageStatus]:
        """Report each step as it happens; the answer is only shown once it has been checked."""
        with self._unit_of_work() as uow:
            temperature = uow.projects.get_settings(exchange.project_id).temperature
        work = agent.run(
            owner_id=exchange.owner_id,
            project_id=exchange.project_id,
            question=exchange.question.content,
            history=exchange.history,
            temperature=temperature,
        )
        try:
            while True:
                try:
                    step = asdict(next(work))
                except StopIteration as done:
                    outcome: AgentOutcome = done.value
                    break
                steps.append(step)
                yield StreamEvent("step", step=step)
        finally:
            work.close()
        sources.extend(_source(number, hit) for number, hit in enumerate(outcome.hits, start=1))
        yield StreamEvent("sources", sources=sources)
        written.append(outcome.answer)
        yield StreamEvent("token", text=outcome.answer)
        return MessageStatus.COMPLETE

    def abandon(self, answer_id: uuid.UUID) -> None:
        """Close an answer whose reader left before it was ever started."""
        with self._unit_of_work() as uow:
            message = uow.messages.get(answer_id)
            if message is not None and message.status == MessageStatus.STREAMING:
                message.status = MessageStatus.STOPPED.value
                uow.commit()

    def recover(self) -> None:
        """Fail answers a previous process left half written."""
        with self._unit_of_work() as uow:
            for message in uow.messages.streaming():
                message.status = MessageStatus.FAILED.value
                message.error_code = "interrupted"
            uow.commit()

    def _generate(self, exchange: Exchange, hits: list[SearchHit]) -> Generator[str]:
        with self._unit_of_work() as uow:
            temperature = uow.projects.get_settings(exchange.project_id).temperature
        question = exchange.question.content
        messages = (
            [
                PromptMessage(role="system", content=SMALL_TALK_PROMPT),
                PromptMessage(role="user", content=question),
            ]
            if not hits
            else [
                PromptMessage(role="system", content=SYSTEM_PROMPT),
                *exchange.history,
                PromptMessage(role="user", content=question_with_sources(question, hits)),
            ]
        )
        model = self._graph_model if exchange.strategy == Strategy.GRAPH else self._model
        yield from self._ollama.chat_stream(
            model, messages, temperature=temperature, context_tokens=self._context_tokens
        )

    def _write_title(self, exchange: Exchange) -> None:
        """Name the chat after its first question; the stand-in stays if the model can't."""
        messages = [
            PromptMessage(role="system", content=TITLE_PROMPT),
            PromptMessage(role="user", content=exchange.question.content),
        ]
        reply = ""
        try:
            for piece in self._ollama.chat_stream(
                self._model, messages, temperature=0, context_tokens=self._context_tokens
            ):
                reply += piece
                if len(reply) > TITLE_REPLY_LIMIT:
                    break
        except OllamaUnavailableError:
            logger.warning("chat_title_failed", extra={"chat_id": str(exchange.question.chat_id)})
            return
        title = clean_title(reply, AUTO_TITLE_LENGTH)
        with self._unit_of_work() as uow:
            chat = uow.chats.get(exchange.question.chat_id, exchange.owner_id)
            # Left alone if the user has renamed it in the meantime.
            if title and chat is not None and chat.title == exchange.stand_in_title:
                chat.title = title
                uow.commit()

    def _finish(
        self,
        answer_id: uuid.UUID,
        content: str,
        status: MessageStatus,
        error_code: str | None,
        sources: list[dict[str, Any]],
        steps: list[dict[str, Any]],
    ) -> ChatMessage | None:
        with self._unit_of_work() as uow:
            message = uow.messages.get(answer_id)
            if message is None:
                return None
            message.content = content
            message.status = status.value
            message.error_code = error_code
            message.sources = sources
            message.steps = steps
            uow.commit()
            return message


def is_small_talk(content: str) -> bool:
    """A greeting or thanks as the whole message, ignoring case and punctuation."""
    words = "".join(c if c.isalnum() or c.isspace() else " " for c in content.casefold())
    return " ".join(words.split()) in SMALL_TALK_PHRASES


def _owned(uow: AuthUnitOfWork, owner_id: uuid.UUID, chat_id: uuid.UUID) -> ChatSession:
    chat = uow.chats.get(chat_id, owner_id)
    if chat is None:
        raise ChatNotFoundError(f"No chat {chat_id} for this user.")
    return chat


def _project_strategy(uow: AuthUnitOfWork, owner_id: uuid.UUID, chat: ChatSession) -> Strategy:
    project = uow.projects.get(chat.project_id, owner_id)
    if project is None:
        raise ChatNotFoundError(f"No project for chat {chat.id}.")
    return Strategy(project.default_strategy)


def _message(
    chat_id: uuid.UUID, role: MessageRole, status: MessageStatus, content: str, now: datetime
) -> ChatMessage:
    return ChatMessage(
        id=uuid.uuid4(),
        chat_id=chat_id,
        role=role.value,
        content=content,
        status=status.value,
        error_code=None,
        strategy=None,
        sources=[],
        steps=[],
        created_at=now,
    )


def _source(number: int, hit: SearchHit) -> dict[str, Any]:
    return {
        "number": number,
        "document_id": str(hit.document_id),
        "document_name": hit.document_name,
        "page": hit.page,
        "excerpt": hit.text[:SOURCE_EXCERPT_LENGTH],
    }
