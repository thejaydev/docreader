import uuid
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.core.config import Settings
from app.evaluation.constants import RunState
from app.evaluation.datasets import load_datasets
from app.evaluation.errors import RunInProgressError
from app.evaluation.judge import METRICS, JudgeSample
from app.evaluation.models import EvalResult, EvalRun
from app.evaluation.question_sets import QuestionSetService
from app.evaluation.ragas_provider import RagasJudge
from app.evaluation.repository import SqlEvalStore
from app.evaluation.runner import RunService
from app.providers.chroma import ChromaStore
from app.providers.embeddings import load_embedding_provider
from app.providers.ollama import OllamaClient
from tests.integration.conftest import migrated_engine, real_settings, temporary_database_url
from tests.integration.support import real_clock
from tests.pdfs import make_pdf

pytestmark = pytest.mark.integration

__all__ = ["migrated_engine", "real_settings", "temporary_database_url"]


def question_sets(store: SqlEvalStore, folder: Path) -> QuestionSetService:
    return QuestionSetService(store, load_datasets(), folder=folder, clock=real_clock, max_pages=50)


@pytest.fixture
def store(migrated_engine: Engine) -> SqlEvalStore:
    return SqlEvalStore(migrated_engine)


def queued() -> EvalRun:
    return EvalRun(
        id=uuid.uuid4(),
        dataset_id="field-handbook",
        dataset_hash="0" * 64,
        chunk_size=800,
        chunk_overlap=120,
        top_k=4,
        embedding_model="all-MiniLM-L6-v2",
        with_answers=False,
        with_ragas=False,
        judged_cases=0,
        max_distance=None,
        strategy="simple",
        min_rerank_score=None,
        state=RunState.QUEUED.value,
        total_cases=20,
        completed_cases=0,
        created_at=real_clock(),
    )


def test_the_database_allows_only_one_unfinished_run(store: SqlEvalStore) -> None:
    first = queued()
    store.add_run(first)

    with pytest.raises(RunInProgressError):
        store.add_run(queued())

    first.state = RunState.COMPLETED.value
    store.save_run(first)
    store.add_run(queued())


def test_a_real_run_finds_the_right_pages(
    store: SqlEvalStore, real_settings: Settings, tmp_path: Path
) -> None:
    vectors = ChromaStore(tmp_path / "chroma")
    embedder = load_embedding_provider(
        real_settings.embedding_model,
        real_settings.embedding_cache_dir,
        real_settings.embedding_device,
    )
    service = RunService(
        store,
        question_sets(store, tmp_path),
        vectors,
        embedder,
        OllamaClient(str(real_settings.ollama_base_url), timeout_seconds=120),
        None,
        answer_model=real_settings.answer_model,
        graph_model=real_settings.graph_model_name,
        graph_seed_min_similarity=real_settings.graph_seed_min_similarity,
        context_tokens=real_settings.ollama_context_tokens,
        clock=real_clock,
        batch_size=32,
        max_pages=50,
    )
    run = service.start(dataset_id="field-handbook", chunk_size=800, chunk_overlap=120, top_k=4)

    assert service.run_next() is True

    scored = service.get(run.id)
    finished, scores = scored.run, scored.scores
    vectors.close()
    assert finished.state == RunState.COMPLETED.value
    assert scores is not None
    print(scores)
    assert scores.hit_rate >= 0.8


def test_real_answers_are_stored_with_their_citations(
    store: SqlEvalStore, real_settings: Settings, tmp_path: Path
) -> None:
    vectors = ChromaStore(tmp_path / "chroma")
    client = OllamaClient(str(real_settings.ollama_base_url), timeout_seconds=120)
    service = RunService(
        store,
        question_sets(store, tmp_path),
        vectors,
        load_embedding_provider(
            real_settings.embedding_model,
            real_settings.embedding_cache_dir,
            real_settings.embedding_device,
        ),
        client,
        None,
        answer_model=real_settings.answer_model,
        graph_model=real_settings.graph_model_name,
        graph_seed_min_similarity=real_settings.graph_seed_min_similarity,
        context_tokens=real_settings.ollama_context_tokens,
        clock=real_clock,
        batch_size=32,
        max_pages=50,
    )
    run = service.start(
        dataset_id="field-handbook",
        chunk_size=800,
        chunk_overlap=120,
        top_k=4,
        with_answers=True,
    )

    service.run_next()

    scored = service.get(run.id)
    finished, answers = scored.run, scored.answers
    results = service.results(run.id)
    vectors.close()
    client.close()
    print(answers)
    for result in results[:4]:
        print(result.case_id, result.cited_pages, result.reference_pages, result.answer)
    assert finished.state == RunState.COMPLETED.value
    assert answers is not None
    assert answers.answered == 20
    print(scored.refusals)
    closest = {
        kind: sorted(
            round(r.retrieved[0]["distance"], 2) for r in results if r.unanswerable is kind
        )
        for kind in (False, True)
    }
    print("closest passage, answerable:", closest[False])
    print("closest passage, unanswerable:", closest[True])
    for result in results:
        if result.refused is not result.unanswerable:
            print("WRONG", result.case_id, result.unanswerable, repr(result.answer))


def test_scores_written_after_the_answers_are_kept(store: SqlEvalStore) -> None:
    run = queued()
    store.add_run(run)
    result = EvalResult(
        run_id=run.id,
        case_id="q01",
        position=0,
        question="Who coordinates the field programme?",
        reference="Dr. Farida Contractor coordinates it.",
        reference_pages=[1],
        retrieved=[],
        precision=0.0,
        recall=0.0,
        f1=0.0,
        hit=False,
        reciprocal_rank=0.0,
        unanswerable=False,
    )
    store.add_result(result)

    result.ragas = {"faithfulness": 0.75, "response_relevancy": None}
    store.save_result(result)

    (saved,) = store.results_of(run.id)
    assert saved.ragas == {"faithfulness": 0.75, "response_relevancy": None}


def test_ragas_scores_a_real_answer(real_settings: Settings) -> None:
    client = OllamaClient(str(real_settings.ollama_base_url), timeout_seconds=120)
    judge = RagasJudge(
        real_settings,
        client,
        load_embedding_provider(
            real_settings.embedding_model,
            real_settings.embedding_cache_dir,
            real_settings.embedding_device,
        ),
    )

    scores = judge.score(
        JudgeSample(
            question="How far apart are the transects at Dumas?",
            answer="The transects are fifty metres apart [1].",
            reference="They are fifty metres apart.",
            contexts=["At Dumas each team lays transects fifty metres apart."],
        )
    )
    print(scores)
    assert judge.ready()
    client.close()
    assert set(scores) == set(METRICS)
    assert scores["faithfulness"] is not None


def test_a_question_set_and_its_questions_are_saved(store: SqlEvalStore, tmp_path: Path) -> None:
    sets = question_sets(store, tmp_path)
    created = sets.upload(
        title="", file_name="notes.pdf", content=make_pdf(["The gauge is read at seven."])
    )

    sets.add_case(created.id, question="When?", reference="At seven.", pages=[1])
    sets.approve(created.id)

    saved = sets.get(created.id)
    assert (saved.approved, [case.question for case in saved.cases]) == (True, ["When?"])
    assert store.get_dataset(uuid.UUID(created.id)) is not None
    sets.delete(created.id)
    assert store.get_dataset(uuid.UUID(created.id)) is None
