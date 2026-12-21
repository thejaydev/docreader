import json
import uuid
from typing import Any

from app.services.search import SearchHit

DOCUMENT = uuid.UUID("a1f4c2e8-6b3d-4a9e-8c17-52d0b9f6e341")


def choose(tool: str, thought: str = "Looking.", **arguments: Any) -> str:
    return json.dumps({"thought": thought, "tool": tool, "arguments": arguments})


def verdict(supported: bool) -> str:
    return json.dumps({"supported": supported})


def hit(page: int, text: str) -> SearchHit:
    return SearchHit(DOCUMENT, "handbook.pdf", page, text, 0.3)


class FakeWorkspace:
    """One project's tools, with fixed results per query and page."""

    def __init__(
        self,
        results: dict[str, list[SearchHit]] | None = None,
        pages: dict[int, str] | None = None,
    ) -> None:
        self.results = results or {}
        self.pages = pages or {}
        self.searched: list[str] = []

    def search(self, query: str) -> list[SearchHit]:
        self.searched.append(query)
        return self.results.get(query, [])

    def read_page(self, document: str, page: int) -> SearchHit | None:
        if document != "handbook.pdf" or page not in self.pages:
            return None
        return SearchHit(DOCUMENT, document, page, self.pages[page], None)

    def list_documents(self) -> list[tuple[str, int]]:
        return [("handbook.pdf", 6)]
