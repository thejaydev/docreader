from app.constants.projects import ALWAYS_AVAILABLE_STRATEGIES, Strategy
from app.core.errors import StrategyUnavailableError


class StrategyCatalog:
    """Which strategies this server can run; an unavailable one is refused, never swapped."""

    def __init__(self, *, has_reranker: bool = False) -> None:
        extra = (Strategy.HYBRID_RERANK,) if has_reranker else ()
        self.available = (*ALWAYS_AVAILABLE_STRATEGIES, *extra, Strategy.AGENTIC, Strategy.GRAPH)

    def require(self, strategy: Strategy) -> None:
        if strategy not in self.available:
            raise StrategyUnavailableError(f"Strategy {strategy} is not available.")
