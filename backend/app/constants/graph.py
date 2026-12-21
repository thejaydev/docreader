from enum import StrEnum


class GraphState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"


class GraphStatus(StrEnum):
    """What a project's graph looks like to the user."""

    NONE = "none"
    QUEUED = "queued"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"


class RelationType(StrEnum):
    REQUIRES = "requires"
    PART_OF = "part of"
    RESPONSIBLE_FOR = "responsible for"
    LOCATED_AT = "located at"
    EXCEPTION_TO = "exception to"
    RELATED_TO = "related to"


ENTITY_TYPES = ("course", "topic", "role", "person", "place", "item", "rule")
ACTIVE_GRAPH_STATES = (GraphState.QUEUED, GraphState.RUNNING)

# A build costs one model run per chunk, so a very large project is refused up front.
MAX_GRAPH_CHUNKS = 400
MAX_ENTITY_NAME_LENGTH = 200
MAX_QUOTE_LENGTH = 1000
# How far a question may reach from the entities it names.
MAX_HOPS = 2
# Entities found by meaning when the question names none, so a loose match stays narrow.
MAX_MEANING_SEEDS = 3
MAX_GRAPH_ENTITIES = 25
MAX_GRAPH_PASSAGES = 8
