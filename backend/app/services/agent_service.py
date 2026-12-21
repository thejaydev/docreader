"""The agent working on one user's project: its tools never reach beyond it."""

import uuid
from collections.abc import Generator, Sequence

from app.providers.ollama import PromptMessage
from app.providers.pdf import read_pages
from app.services.agent import MAX_PAGE_CHARACTERS, Agent, AgentOutcome, AgentStep
from app.services.search import SearchHit, SearchService
from app.services.storage import DocumentFiles


class ProjectWorkspace:
    def __init__(
        self,
        search: SearchService,
        files: DocumentFiles,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        max_pages: int,
        top_k: int | None,
    ) -> None:
        self._search = search
        self._files = files
        self._owner_id = owner_id
        self._project_id = project_id
        self._max_pages = max_pages
        self._top_k = top_k

    def search(self, query: str) -> list[SearchHit]:
        return self._search.search(
            owner_id=self._owner_id,
            project_id=self._project_id,
            query=query,
            top_k=self._top_k,
            strategy=self._search.best_strategy,
        )

    def read_page(self, document: str, page: int) -> SearchHit | None:
        wanted = document.strip().casefold()
        for found in self._search.documents(self._owner_id, self._project_id):
            if found.original_name.casefold() != wanted:
                continue
            content = self._files.read(found.owner_id, found.storage_key)
            pages = read_pages(content, self._max_pages)
            if not 1 <= page <= len(pages) or not pages[page - 1]:
                return None
            text = pages[page - 1][:MAX_PAGE_CHARACTERS]
            return SearchHit(found.id, found.original_name, page, text, None)
        return None

    def list_documents(self) -> list[tuple[str, int]]:
        documents = self._search.documents(self._owner_id, self._project_id)
        return [(found.original_name, found.page_count) for found in documents]


class AgentService:
    def __init__(
        self, agent: Agent, search: SearchService, files: DocumentFiles, *, max_pages: int
    ) -> None:
        self._agent = agent
        self._search = search
        self._files = files
        self._max_pages = max_pages

    def has_sources(self, owner_id: uuid.UUID, project_id: uuid.UUID) -> bool:
        return bool(self._search.documents(owner_id, project_id))

    def gather(
        self,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        question: str,
        top_k: int | None = None,
    ) -> tuple[list[SearchHit], list[AgentStep]]:
        """Run the agent to the end and give back what it gathered and did."""
        work = self.run(owner_id=owner_id, project_id=project_id, question=question, top_k=top_k)
        steps: list[AgentStep] = []
        while True:
            try:
                steps.append(next(work))
            except StopIteration as done:
                return done.value.evidence, steps

    def run(
        self,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        question: str,
        history: Sequence[PromptMessage] = (),
        temperature: float = 0.0,
        top_k: int | None = None,
    ) -> Generator[AgentStep, None, AgentOutcome]:
        workspace = ProjectWorkspace(
            self._search,
            self._files,
            owner_id=owner_id,
            project_id=project_id,
            max_pages=self._max_pages,
            top_k=top_k,
        )
        return self._agent.run(question, workspace, history=history, temperature=temperature)
