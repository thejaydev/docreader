from enum import StrEnum


class Strategy(StrEnum):
    SIMPLE = "simple"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"
    AGENTIC = "agentic"
    GRAPH = "graph"


# Agentic and graph are offered too (graph answers once a graph is built); hybrid + rerank
# joins when its model is downloaded.
ALWAYS_AVAILABLE_STRATEGIES = (Strategy.SIMPLE, Strategy.HYBRID)

MAX_PROJECT_NAME_LENGTH = 120
MAX_PROJECT_DESCRIPTION_LENGTH = 2000

MIN_CHUNK_SIZE = 200
MAX_CHUNK_SIZE = 2000
MAX_OVERLAP_SHARE = 0.5
MIN_TOP_K = 1
MAX_TOP_K = 10
MIN_TEMPERATURE = 0.0
MAX_TEMPERATURE = 1.0

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_CURSOR_LENGTH = 200
