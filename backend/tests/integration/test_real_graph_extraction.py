import pytest

from app.core.config import Settings
from app.services.graph_extraction import extract_chunk
from tests.integration.test_real_ollama import connect

pytestmark = pytest.mark.integration

PASSAGE = (
    "Advanced Estuary Modelling (AE401) requires Coastal Ecology. "
    "Dr. Anil Shah is responsible for Coastal Ecology. "
    "Field Methods takes place at the Dumas Field Station."
)


def test_the_real_model_reads_a_passage_into_checked_relations(real_settings: Settings) -> None:
    client = connect(real_settings)
    model = real_settings.graph_model or real_settings.judge_model
    if model not in client.list_installed_models():
        client.close()
        pytest.skip(f"{model} is not installed.")

    found = extract_chunk(
        client, model, PASSAGE, context_tokens=real_settings.ollama_context_tokens
    )
    client.close()

    facts = {(r.source, r.relation.value, r.target) for r in found.relations}
    assert not found.unreadable
    assert ("advanced estuary modelling", "requires", "coastal ecology") in facts
    assert ("anil shah", "responsible for", "coastal ecology") in facts
    assert all(r.quote in PASSAGE for r in found.relations)
