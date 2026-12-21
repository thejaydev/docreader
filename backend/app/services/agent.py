"""Agentic RAG: the model picks tools and drafts; code decides what is allowed and when to stop."""

import json
import re
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from app.providers.ollama import OllamaServer, PromptMessage
from app.services.prompts import (
    AGENT_CHECK_PROMPT,
    AGENT_CHOOSE_PROMPT,
    REFUSAL_ANSWER,
    SYSTEM_PROMPT,
    is_refusal,
    question_with_sources,
)
from app.services.search import SearchHit

MAX_TOOL_CALLS = 6
MAX_SEARCHES = 3
MAX_QUERY_CHARACTERS = 500
MAX_EVIDENCE_CHARACTERS = 12_000
MAX_PAGE_CHARACTERS = 4_000
MAX_THOUGHT_CHARACTERS = 200
_CITATION_MARK = re.compile(r"\s*\[\d+\]")
_PARTLY_MISSING = re.compile(r"(could not|couldn't) find", re.IGNORECASE)
_MISSING_SENTENCE = re.compile(
    r"[^.!?\n]*(?:could not|couldn't) find[^.!?\n]*[.!?]?", re.IGNORECASE
)

CHOICE_SCHEMA: dict[str, Any] = {
    "type": "object",
    # Order matters: the reply is written in it, so the thought comes before the action.
    "properties": {
        "thought": {"type": "string"},
        "tool": {"type": "string", "enum": ["search", "read_page", "list_documents"]},
        "arguments": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "document": {"type": "string"},
                "page": {"type": "integer"},
            },
        },
    },
    "required": ["thought", "tool", "arguments"],
}
CHECK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}},
    "required": ["supported"],
}


class Workspace(Protocol):
    """The tools, already bound to what one question may see."""

    def search(self, query: str) -> list[SearchHit]: ...

    def read_page(self, document: str, page: int) -> SearchHit | None: ...

    def list_documents(self) -> list[tuple[str, int]]: ...


@dataclass(frozen=True)
class AgentStep:
    """What was done, never the model's reasoning."""

    number: int
    action: str
    input: str
    result: str
    seconds: float


@dataclass(frozen=True)
class AgentOutcome:
    answer: str
    # What the answer's citation numbers refer to; empty for a refusal.
    hits: list[SearchHit]
    # Everything gathered, cited or not.
    evidence: list[SearchHit] = field(default_factory=list)


class _Next(TypedDict):
    node: str


@dataclass
class _Run:
    question: str
    hits: list[SearchHit] = field(default_factory=list)
    listing: str = ""
    searches: list[str] = field(default_factory=list)
    calls: int = 0
    made: set[str] = field(default_factory=set)
    repeats: int = 0
    choice: tuple[str, dict[str, Any]] | None = None
    draft: str = ""
    # The last supported draft, even a partial one: better than nothing at a limit.
    best: str = ""
    best_hits: list[SearchHit] = field(default_factory=list)
    steps: list[AgentStep] = field(default_factory=list)
    thought: str = ""
    # A tool's step is timed from the moment the model started choosing it.
    chose_at: float = 0.0
    # The model's own view of the loop: thought, action and observation. Never saved or shown.
    history: list[str] = field(default_factory=list)


class Agent:
    def __init__(
        self,
        ollama: OllamaServer,
        *,
        model: str,
        context_tokens: int,
        time_limit_seconds: float,
        clock: Callable[[], float],
    ) -> None:
        self._ollama = ollama
        self._model = model
        self._context_tokens = context_tokens
        self._time_limit = time_limit_seconds
        self._clock = clock

    def run(
        self,
        question: str,
        workspace: Workspace,
        *,
        history: Sequence[PromptMessage] = (),
        temperature: float = 0.0,
    ) -> Generator[AgentStep, None, AgentOutcome]:
        """Yield each step as it finishes and return the answer. Closing stops the loop."""
        run = _Run(question)
        deadline = self._clock() + self._time_limit
        graph: StateGraph[_Next] = StateGraph(_Next)
        graph.add_node("choose", lambda _: {"node": self._choose(run, deadline)})
        graph.add_node("act", lambda _: {"node": self._act(run, workspace)})
        graph.add_node("check", lambda _: {"node": self._check(run, history, temperature)})
        graph.add_edge(START, "choose")
        for node in ("choose", "act", "check"):
            graph.add_conditional_edges(node, lambda state: state["node"])
        sent = 0
        for _ in graph.compile().stream(
            {"node": "choose"}, {"recursion_limit": 8 * MAX_TOOL_CALLS}
        ):
            yield from run.steps[sent:]
            sent = len(run.steps)
        if not run.best:
            return AgentOutcome(REFUSAL_ANSWER, [], run.hits)
        return AgentOutcome(run.best, run.best_hits, run.hits)

    def _record(self, run: _Run, action: str, given: str, result: str, started: float) -> None:
        step = AgentStep(len(run.steps) + 1, action, given, result, self._clock() - started)
        run.steps.append(step)

    def _choose(self, run: _Run, deadline: float) -> str:
        started = self._clock()
        if run.calls >= MAX_TOOL_CALLS or started >= deadline:
            reason = "tool call limit" if run.calls >= MAX_TOOL_CALLS else "time limit"
            self._record(run, "stop", "", reason, started)
            return END
        earlier = "\n".join(f"{n}. {entry}" for n, entry in enumerate(run.history, 1))
        state = (
            f"Question: {run.question}\nEarlier steps:\n{earlier or '(none)'}\n"
            f"<evidence>\n{_evidence(run)}\n</evidence>"
        )
        reply = self._ask_json(AGENT_CHOOSE_PROMPT, state, CHOICE_SCHEMA)
        tool, arguments = reply.get("tool"), reply.get("arguments")
        if not isinstance(tool, str) or not isinstance(arguments, dict):
            self._record(run, "stop", "", "unreadable choice", started)
            return END
        run.calls += 1
        run.choice = (tool, arguments)
        run.chose_at = started
        run.thought = str(reply.get("thought") or "")[:MAX_THOUGHT_CHARACTERS]
        return "act"

    def _act(self, run: _Run, workspace: Workspace) -> str:
        started = run.chose_at
        tool, arguments = run.choice or ("", {})
        query = str(arguments.get("query") or "").strip()
        document, page = arguments.get("document"), arguments.get("page")
        given = {"search": query, "read_page": f"{document}, page {page}"}.get(tool, "")
        signature = f"{tool}:{given.casefold()}"
        action = f"{tool[:40]} {json.dumps(arguments)[:MAX_QUERY_CHARACTERS]}"
        run.history.append(f"Thought: {run.thought} Action: {action} Observation:")
        if signature in run.made:
            run.repeats += 1
            if run.repeats > 1:
                self._record(run, "stop", given, "repeated call", started)
                return END
            _observe(run, "rejected: already done, so do something different")
            self._record(run, tool, given, "rejected: already done", started)
            return "choose"
        run.made.add(signature)

        found: list[SearchHit]
        if tool == "search" and 0 < len(query) <= MAX_QUERY_CHARACTERS:
            if len(run.searches) >= MAX_SEARCHES:
                _observe(run, "rejected: no searches left")
                self._record(run, tool, given, "rejected: search limit", started)
                return "choose"
            run.searches.append(query)
            found = workspace.search(query)
        elif tool == "read_page" and isinstance(document, str) and isinstance(page, int):
            whole = workspace.read_page(document, page)
            if whole is None:
                _observe(run, "rejected: no such page")
                self._record(run, tool, given, "rejected: no such page", started)
                return "choose"
            found = [whole]
        elif tool == "list_documents":
            names = [f"{name} ({pages} pages)" for name, pages in workspace.list_documents()]
            run.listing = "Documents in this project:\n" + "\n".join(names)
            _observe(run, f"{len(names)} documents")
            self._record(run, tool, given, f"{len(names)} documents", started)
            return "check"
        else:
            _observe(run, "rejected: not a valid call")
            self._record(run, tool[:40], given[:100], "rejected: not a valid call", started)
            return "choose"

        added = _add(run, found)
        _observe(run, f"{added} new passages")
        self._record(run, tool, given, f"{added} new passages", started)
        return "check" if added else "choose"

    def _check(self, run: _Run, history: Sequence[PromptMessage], temperature: float) -> str:
        started = self._clock()
        asked = question_with_sources(run.question, run.hits)
        if run.listing:
            asked = f"{run.listing}\n\n{asked}"
        messages = [
            PromptMessage(role="system", content=SYSTEM_PROMPT),
            *history,
            PromptMessage(role="user", content=asked),
        ]
        run.draft = "".join(
            self._ollama.chat_stream(
                self._model,
                messages,
                temperature=temperature,
                context_tokens=self._context_tokens,
            )
        )
        if is_refusal(run.draft):
            _observe(run, "; the draft found no answer in the evidence")
            self._record(run, "check", "", "not found yet", started)
            return "choose"
        verdict = self._ask_json(
            AGENT_CHECK_PROMPT,
            f"Question: {run.question}\n<evidence>\n{_evidence(run)}\n</evidence>\n"
            f"Answer: {_claims(run.draft)}",
            CHECK_SCHEMA,
        )
        if verdict.get("supported") is not True:
            _observe(run, "; draft rejected: the evidence does not support it")
            self._record(run, "check", "", "not supported", started)
            return "choose"
        run.best, run.best_hits = run.draft, list(run.hits)
        if _PARTLY_MISSING.search(run.draft):
            missing = " ".join(found.strip() for found in _MISSING_SENTENCE.findall(run.draft))
            _observe(run, f"; only part was answered: {missing}")
            self._record(run, "check", "", "partly found", started)
            return "choose"
        self._record(run, "check", "", "supported", started)
        return END

    def _ask_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """The model's checked JSON reply; empty when it cannot be read."""
        reply = self._ollama.chat_json(
            self._model,
            [
                PromptMessage(role="system", content=system),
                PromptMessage(role="user", content=user),
            ],
            schema=schema,
            context_tokens=self._context_tokens,
        )
        try:
            value = json.loads(reply)
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}


def _observe(run: _Run, text: str) -> None:
    separator = "" if text.startswith(";") else " "
    run.history[-1] += f"{separator}{text}"


def _claims(draft: str) -> str:
    """What the draft asserts: no citation numbers, nothing about what it did not find."""
    return _MISSING_SENTENCE.sub("", _CITATION_MARK.sub("", draft)).strip()


def _evidence(run: _Run) -> str:
    parts = [f"[{hit.document_name}, page {hit.page}]\n{hit.text}" for hit in run.hits]
    if run.listing:
        parts.insert(0, run.listing)
    return "\n\n".join(parts) or "(none)"


def _add(run: _Run, found: list[SearchHit]) -> int:
    """Append unseen passages that fit. Order never changes, so citation numbers stay true."""
    seen = {(hit.document_id, hit.page, hit.text) for hit in run.hits}
    size = sum(len(hit.text) for hit in run.hits)
    added = 0
    for hit in found:
        key = (hit.document_id, hit.page, hit.text)
        if key in seen or size + len(hit.text) > MAX_EVIDENCE_CHARACTERS:
            continue
        run.hits.append(hit)
        seen.add(key)
        size += len(hit.text)
        added += 1
    return added
