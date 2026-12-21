"""A question set and its PDF; reads the sets that ship with the app."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SAMPLE_DIR = Path(__file__).parent / "sample"


class Case(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    question: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    reference_pages: list[int] = Field(default_factory=list)
    # The document does not answer it: the right reply is a refusal.
    unanswerable: bool = False
    category: str
    smoke: bool = False

    @model_validator(mode="after")
    def pages_go_with_an_answer(self) -> Self:
        if self.unanswerable == bool(self.reference_pages):
            raise ValueError("Answer pages belong to answerable questions only, and all of them.")
        return self


class _CaseFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    cases: list[Case] = Field(min_length=1)


@dataclass(frozen=True)
class Dataset:
    id: str
    title: str
    description: str
    cases: tuple[Case, ...]
    pdf_path: Path
    content_hash: str
    page_count: int | None = None
    approved: bool = True
    builtin: bool = True


def load_datasets(root: Path = SAMPLE_DIR) -> dict[str, Dataset]:
    """Read every set once; a broken file stops the server at startup, not during a run."""
    datasets = {}
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        questions = (folder / "questions.json").read_bytes()
        pdf_path = folder / "document.pdf"
        parsed = _CaseFile.model_validate_json(questions)
        datasets[folder.name] = Dataset(
            id=folder.name,
            title=parsed.title,
            description=parsed.description,
            cases=tuple(parsed.cases),
            pdf_path=pdf_path,
            content_hash=hashlib.sha256(pdf_path.read_bytes() + questions).hexdigest(),
        )
    return datasets
