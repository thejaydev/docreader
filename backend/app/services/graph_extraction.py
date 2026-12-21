"""Reads one chunk into entities and relations, and keeps only what the chunk really says."""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from app.constants.graph import (
    ENTITY_TYPES,
    MAX_ENTITY_NAME_LENGTH,
    MAX_QUOTE_LENGTH,
    RelationType,
)
from app.providers.ollama import OllamaServer, PromptMessage
from app.services.prompts import GRAPH_EXTRACT_PROMPT

REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "type": {"type": "string"}},
                "required": ["name", "type"],
            },
        },
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "from": {"type": "string"},
                    "type": {"type": "string"},
                    "to": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["from", "type", "to", "quote"],
            },
        },
    },
    "required": ["entities", "relations"],
}
_TITLES = re.compile(r"\b(dr|prof|mr|mrs|ms)\b\.?\s*", re.IGNORECASE)
_BRACKETED = re.compile(r"\([^)]*\)")


@dataclass(frozen=True)
class FoundRelation:
    source: str
    target: str
    relation: RelationType
    quote: str


@dataclass
class Extraction:
    """What one chunk gave, and how much of the model's reply had to be thrown away."""

    entities: dict[str, tuple[str, str]] = field(default_factory=dict)  # key -> (name, type)
    relations: list[FoundRelation] = field(default_factory=list)
    dropped_type: int = 0
    dropped_ends: int = 0
    dropped_quote: int = 0
    unreadable: bool = False


def entity_key(name: str) -> str:
    """Names that differ only in case, titles, codes in brackets or punctuation are one entity."""
    plain = unicodedata.normalize("NFKC", name).casefold()
    plain = _TITLES.sub("", _BRACKETED.sub("", plain))
    return squash(plain)


def squash(text: str) -> str:
    """Lower case with punctuation and spacing flattened; combining marks stay in their word."""
    spaced = "".join(
        c if unicodedata.category(c)[0] in "LMN" else " "
        for c in unicodedata.normalize("NFKC", text).casefold()
    )
    return " ".join(spaced.split())


def extract_chunk(
    ollama: OllamaServer, model: str, chunk_text: str, *, context_tokens: int
) -> Extraction:
    """One model run over one chunk. A reply that cannot be read counts as nothing found."""
    messages = [
        PromptMessage(role="system", content=GRAPH_EXTRACT_PROMPT),
        PromptMessage(role="user", content=f"Passage: {chunk_text}"),
    ]
    try:
        reply = ollama.chat_json(
            model, messages, schema=REPLY_SCHEMA, context_tokens=context_tokens
        )
        return check_reply(json.loads(reply), chunk_text)
    except ValueError, TypeError, KeyError, AttributeError:
        return Extraction(unreadable=True)


def check_reply(data: dict[str, Any], chunk_text: str) -> Extraction:
    """Keep a relation only if its type is known, both ends are listed and its quote is there."""
    found = Extraction()
    for entity in data["entities"]:
        name, kind = str(entity["name"]).strip(), str(entity["type"]).strip().casefold()
        key = entity_key(name)
        if key and len(name) <= MAX_ENTITY_NAME_LENGTH and kind in ENTITY_TYPES:
            found.entities.setdefault(key, (name, kind))
    chunk = squash(chunk_text)
    for raw in data["relations"]:
        try:
            relation = RelationType(str(raw["type"]).strip().casefold())
        except ValueError:
            found.dropped_type += 1
            continue
        source, target = entity_key(str(raw["from"])), entity_key(str(raw["to"]))
        if source not in found.entities or target not in found.entities or source == target:
            found.dropped_ends += 1
            continue
        quote = str(raw["quote"]).strip()
        if not quote or len(quote) > MAX_QUOTE_LENGTH or squash(quote) not in chunk:
            found.dropped_quote += 1
            continue
        found.relations.append(FoundRelation(source, target, relation, quote))
    return found
