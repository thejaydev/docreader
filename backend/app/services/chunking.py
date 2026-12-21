from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True)
class Chunk:
    page: int
    index: int
    text: str


def split_pages(pages: list[str], chunk_size: int, chunk_overlap: int) -> list[Chunk]:
    """Split page by page, so every chunk can be traced to exactly one page."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return [
        Chunk(page=number, index=index, text=piece)
        for number, text in enumerate(pages, start=1)
        for index, piece in enumerate(splitter.split_text(text))
    ]
