import json
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.evaluation.constants import RunState
from app.main import create_app
from app.services.prompts import REFUSAL_ANSWER, SYSTEM_PROMPT
from tests.api.helpers import API
from tests.api.test_projects import bearer
from tests.evaluation.fake_judge import FakeJudge
from tests.evaluation.fakes import InMemoryEvalStore
from tests.fakes.agent import choose, verdict
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.support import FakeDatabase, FakeEmbedder, FakeOllama, FakeReranker, FakeVectorStore

EVALUATION = f"{API}/evaluation"
RUNS = f"{EVALUATION}/runs"
SET = "field-handbook"
SETTINGS = {"dataset_id": SET, "chunk_size": 800, "chunk_overlap": 120, "top_k": 4}


def finish(app: FastAPI) -> None:
    app.state.evaluation_worker.run_pending()


def started(admin: TestClient, **changes: object) -> str:
    response = admin.post(RUNS, json={**SETTINGS, **changes})
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/datasets"), ("get", "/runs"), ("post", "/runs")],
)
def test_only_administrators_may_use_it(
    app: FastAPI, student: TestClient, method: str, path: str
) -> None:
    assert student.request(method, EVALUATION + path).status_code == 403
    assert TestClient(app).request(method, EVALUATION + path).status_code == 401


def test_the_sample_set_can_be_listed_and_previewed(admin: TestClient) -> None:
    items = {item["id"]: item for item in admin.get(f"{EVALUATION}/datasets").json()["items"]}
    detail = admin.get(f"{EVALUATION}/datasets/{SET}").json()

    assert {key: item["question_count"] for key, item in items.items()} == {
        SET: 26,
        "course-catalogue": 15,
    }
    assert detail["cases"][0]["reference_pages"] == [1]


@pytest.mark.parametrize("unknown", ["nothing", "..%2F..%2Fetc"])
def test_an_unknown_set_is_not_found(admin: TestClient, unknown: str) -> None:
    assert admin.get(f"{EVALUATION}/datasets/{unknown}").status_code == 404
    assert admin.post(RUNS, json={**SETTINGS, "dataset_id": unknown}).status_code in {404, 422}


@pytest.mark.parametrize(
    "changes",
    [{"top_k": 0}, {"top_k": 11}, {"chunk_size": 100}, {"chunk_overlap": 700}, {"extra": 1}],
)
def test_bad_settings_are_rejected(admin: TestClient, changes: dict[str, int]) -> None:
    assert admin.post(RUNS, json={**SETTINGS, **changes}).status_code == 422


def test_a_run_scores_every_question_and_leaves_no_passages_behind(
    app: FastAPI, admin: TestClient, vectors: FakeVectorStore
) -> None:
    run_id = started(admin, top_k=10)
    assert admin.get(f"{RUNS}/{run_id}").json()["state"] == "queued"

    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["completed_cases"], run["total_cases"]) == ("completed", 26, 26)
    assert run["scores"]["scored"] == 20
    for name in ("precision", "recall", "f1", "hit_rate", "mrr"):
        assert 0 <= run["scores"][name] <= 1
    case = admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert case["reference_pages"] == [1]
    assert case["retrieved"][0].keys() == {
        "page",
        "distance",
        "text",
        "semantic_rank",
        "keyword_rank",
        "rerank_score",
    }
    assert [c["case_id"] for c in run["cases"]][:2] == ["q01", "q02"]
    assert vectors.records == {}


def test_a_second_run_waits_for_the_first(app: FastAPI, admin: TestClient) -> None:
    started(admin)

    assert admin.post(RUNS, json=SETTINGS).status_code == 409
    finish(app)
    assert admin.post(RUNS, json=SETTINGS).status_code == 202


def test_a_queued_run_can_be_cancelled_once(app: FastAPI, admin: TestClient) -> None:
    run_id = started(admin)

    assert admin.post(f"{RUNS}/{run_id}/cancel").json()["state"] == "cancelled"
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["completed_cases"], run["scores"]) == ("cancelled", 0, None)
    assert admin.post(f"{RUNS}/{run_id}/cancel").status_code == 409


def test_a_failing_vector_store_fails_the_run_without_scores(
    app: FastAPI, admin: TestClient, vectors: FakeVectorStore
) -> None:
    vectors.fail_after_upsert = True
    run_id = started(admin)

    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"], run["scores"]) == (
        "failed",
        "search_unavailable",
        None,
    )
    assert vectors.records == {}


def test_a_run_left_running_by_a_stopped_server_is_marked_interrupted(
    app: FastAPI, admin: TestClient, evaluations: InMemoryEvalStore
) -> None:
    run_id = started(admin)
    evaluations.runs[uuid.UUID(run_id)].state = RunState.RUNNING.value

    app.state.evaluation_worker.recover()

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"]) == ("failed", "interrupted")


@pytest.mark.parametrize("path", ["", "/cases/q01", "/cancel"])
def test_an_unknown_run_is_not_found(admin: TestClient, path: str) -> None:
    address = f"{RUNS}/{uuid.uuid4()}{path}"
    method = "post" if path == "/cancel" else "get"

    assert admin.request(method, address).status_code == 404


def test_runs_are_listed_newest_first(app: FastAPI, admin: TestClient, clock: FakeClock) -> None:
    first = started(admin)
    finish(app)
    clock.advance(1)
    second = started(admin, top_k=8)
    finish(app)

    assert [run["id"] for run in admin.get(RUNS).json()["items"]] == [second, first]


def test_a_retrieval_only_run_never_calls_the_model(
    app: FastAPI, admin: TestClient, ollama: FakeOllama
) -> None:
    run_id = started(admin)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["with_answers"], run["answer_model"], run["answers"]) == (False, None, None)
    first = run["cases"][0]
    assert (first["cited"], first["cited_right_page"], first["seconds"]) == (None, None, None)
    assert ollama.calls == []


def test_a_run_with_answers_asks_the_model_the_way_chat_does(
    app: FastAPI, admin: TestClient, ollama: FakeOllama
) -> None:
    run_id = started(admin, with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["with_answers"]) == ("completed", True)
    assert run["answers"]["answered"] == 20
    assert run["answers"]["cited_rate"] == 1
    assert 0 <= run["answers"]["right_page_rate"] <= 1
    assert run["answers"]["mean_seconds"] >= 0
    assert len(ollama.calls) == 26
    assert run["cases"][0]["cited"] is True
    assert run["cases"][0]["cited_right_page"] in {True, False}
    assert run["cases"][0]["seconds"] >= 0
    system, user = ollama.calls[0]["messages"]
    assert system["content"] == SYSTEM_PROMPT
    assert "<sources>" in user["content"]
    assert ollama.calls[0]["temperature"] == 0
    case = admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert case["answer"] == "Fifty metres apart [1]."
    assert case["citations_valid"] is True
    assert case["cited_pages"] == [case["retrieved"][0]["page"]]


def test_an_uncited_answer_counts_against_the_citation_rate(
    app: FastAPI, admin: TestClient, ollama: FakeOllama
) -> None:
    ollama.tokens = ["I think it is fifty."]
    run_id = started(admin, with_answers=True)
    finish(app)

    answers = admin.get(f"{RUNS}/{run_id}").json()["answers"]
    assert (answers["cited_rate"], answers["right_page_rate"]) == (0, 0)


def test_a_model_that_stops_fails_the_run_and_keeps_no_half_answer(
    app: FastAPI, admin: TestClient, ollama: FakeOllama
) -> None:
    ollama.fail_after = 1
    run_id = started(admin, with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"]) == ("failed", "model_unavailable")
    assert (run["completed_cases"], run["answers"], run["cases"]) == (0, None, [])


JUDGED = {"with_answers": True, "with_ragas": True}
RAGAS = {
    "context_precision",
    "context_recall",
    "context_entity_recall",
    "noise_sensitivity",
    "faithfulness",
    "response_relevancy",
    "answer_correctness",
}


def test_a_run_can_be_scored_with_ragas(app: FastAPI, admin: TestClient, judge: FakeJudge) -> None:
    run_id = started(admin, **JUDGED)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["judged_cases"], run["judge_model"]) == (
        "completed",
        26,
        "qwen2.5:7b",
    )
    assert {score["name"] for score in run["ragas"]} == RAGAS
    assert run["ragas"][0] == {"name": "context_precision", "mean": 0.5, "scored": 20, "failed": 0}
    assert run["cases"][0]["ragas"] == dict.fromkeys(RAGAS, 0.5)
    assert admin.get(f"{RUNS}/{run_id}/cases/q01").json()["ragas"]["faithfulness"] == 0.5
    sample = judge.samples[0]
    assert sample.answer == "Fifty metres apart [1]."
    assert sample.contexts
    assert sample.reference


def test_a_metric_the_judge_could_not_score_is_failed_not_zero(
    app: FastAPI, admin: TestClient, judge: FakeJudge
) -> None:
    judge.failing = {"faithfulness"}
    run_id = started(admin, **JUDGED)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    by_name = {score["name"]: score for score in run["ragas"]}
    assert by_name["faithfulness"] == {
        "name": "faithfulness",
        "mean": None,
        "scored": 0,
        "failed": 20,
    }
    assert run["cases"][0]["ragas"]["faithfulness"] is None


def test_a_run_without_ragas_never_calls_the_judge(
    app: FastAPI, admin: TestClient, judge: FakeJudge
) -> None:
    run_id = started(admin, with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["with_ragas"], run["ragas"], run["judge_model"]) == (False, None, None)
    assert run["cases"][0]["ragas"] is None
    assert judge.samples == []


@pytest.mark.parametrize(
    "changes",
    [
        {"with_ragas": True},
        {**JUDGED, "chunk_size": 2000, "top_k": 10},
    ],
)
def test_ragas_needs_answers_and_passages_that_fit_the_judge(
    admin: TestClient, changes: dict[str, object]
) -> None:
    assert admin.post(RUNS, json={**SETTINGS, **changes}).status_code == 422


def test_ragas_is_refused_when_the_judge_is_not_available(
    admin: TestClient, judge: FakeJudge
) -> None:
    judge.available = False

    response = admin.post(RUNS, json={**SETTINGS, **JUDGED})

    assert (response.status_code, response.json()["code"]) == (409, "judge_unavailable")
    assert admin.get(RUNS).json()["items"] == []


def test_a_judge_that_stops_fails_the_run_and_keeps_the_answers(
    app: FastAPI, admin: TestClient, judge: FakeJudge
) -> None:
    judge.unreachable = True
    run_id = started(admin, **JUDGED)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"]) == ("failed", "model_unavailable")
    assert run["answers"]["answered"] == 20
    assert run["judged_cases"] == 0


def test_unanswerable_questions_are_left_out_of_the_scores(
    app: FastAPI, admin: TestClient, judge: FakeJudge
) -> None:
    run_id = started(admin, **JUDGED)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["scores"]["scored"], run["answers"]["answered"]) == (20, 20)
    assert len(judge.samples) == 20
    last = run["cases"][-1]
    assert (last["unanswerable"], last["precision"], last["hit"], last["cited"]) == (
        True,
        None,
        None,
        None,
    )
    assert last["ragas"] is None


@pytest.mark.parametrize(
    ("tokens", "correctly", "wrongly"),
    [
        (["I could not find that in your documents."], 6, 20),
        (["Fifty metres apart [1]."], 0, 0),
        (["It is one kilometre [1]. I could not find that in your documents."], 0, 0),
    ],
)
def test_refusals_are_counted(
    app: FastAPI,
    admin: TestClient,
    ollama: FakeOllama,
    tokens: list[str],
    correctly: int,
    wrongly: int,
) -> None:
    ollama.tokens = tokens
    run_id = started(admin, with_answers=True)
    finish(app)

    assert admin.get(f"{RUNS}/{run_id}").json()["refusals"] == {
        "unanswerable": 6,
        "refused_correctly": correctly,
        "answerable": 20,
        "wrongly_refused": wrongly,
    }


def test_there_are_no_refusal_scores_without_answers(app: FastAPI, admin: TestClient) -> None:
    run_id = started(admin)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["refusals"], run["max_distance"]) == (None, None)


@pytest.mark.parametrize(("cutoff", "calls"), [(0.0, 0), (2.0, 26)])
def test_the_cut_off_decides_whether_the_model_is_asked(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    cutoff: float,
    calls: int,
) -> None:
    ollama = FakeOllama([], tokens=["Fifty metres apart [1]."])
    app = create_app(
        ready_settings.model_copy(update={"retrieval_max_distance": cutoff}),
        ollama=ollama,
        database=FakeDatabase(),
        vector_store=FakeVectorStore(),
        auth_unit_of_work=store.unit_of_work,
        password_hasher=hasher,
        clock=clock,
        embedder=FakeEmbedder(),
        evaluation_store=InMemoryEvalStore(),
        evaluation_judge=FakeJudge(),
    )
    admin = bearer(app, store.add_user("meera.iyer@vnsgu.ac.in", role="admin"))
    run_id = started(admin, with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["max_distance"]) == ("completed", cutoff)
    assert len(ollama.calls) == calls
    assert run["scores"]["scored"] == 20
    if calls == 0:
        assert run["refusals"]["refused_correctly"] == 6
        assert run["answers"]["mean_seconds"] is None


def test_a_run_uses_the_chosen_strategy(app: FastAPI, admin: TestClient) -> None:
    run_id = started(admin, strategy="hybrid")
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    case = admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert (run["strategy"], run["state"]) == ("hybrid", "completed")
    assert any(passage["keyword_rank"] for passage in case["retrieved"])


def test_an_agentic_run_records_each_case_s_steps(
    app: FastAPI, admin: TestClient, ollama: FakeOllama
) -> None:
    ollama.choices = [choose("search", query="salinity")] * 26
    ollama.verdicts = [verdict(True)] * 26
    run_id = started(admin, strategy="agentic", with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    case = admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert (run["state"], run["mean_steps"]) == ("completed", 2)
    assert [step["action"] for step in case["steps"]] == ["search", "check"]
    assert case["retrieved"]


def test_a_run_is_simple_unless_said_otherwise(admin: TestClient) -> None:
    assert admin.post(RUNS, json=SETTINGS).json()["strategy"] == "simple"


def test_an_unbuilt_strategy_cannot_be_run(admin: TestClient) -> None:
    response = admin.post(RUNS, json={**SETTINGS, "strategy": "hybrid_rerank"})

    assert response.json()["code"] == "strategy_unavailable"


COORDINATOR = "coordinated by Dr. Farida Contractor"
COORDINATOR_REPLY = json.dumps(
    {
        "entities": [
            {"name": "Coastal Studies Field Programme", "type": "course"},
            {"name": "Dr. Farida Contractor", "type": "person"},
        ],
        "relations": [
            {
                "from": "Dr. Farida Contractor",
                "type": "responsible for",
                "to": "Coastal Studies Field Programme",
                "quote": COORDINATOR,
            }
        ],
    }
)


@pytest.fixture
def graph_app(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
    vectors: FakeVectorStore,
    ollama: FakeOllama,
) -> FastAPI:
    ollama.extractions["coordinated by Dr. Farida"] = COORDINATOR_REPLY
    return create_app(
        ready_settings.model_copy(update={"graph_seed_min_similarity": 0.4}),
        ollama=ollama,
        database=FakeDatabase(),
        vector_store=vectors,
        auth_unit_of_work=store.unit_of_work,
        password_hasher=hasher,
        clock=clock,
        embedder=FakeEmbedder(),
        evaluation_store=InMemoryEvalStore(),
        evaluation_judge=FakeJudge(),
    )


@pytest.fixture
def graph_admin(graph_app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    return bearer(graph_app, store.add_user("meera.iyer@vnsgu.ac.in", role="admin"))


def test_a_graph_run_builds_a_graph_from_the_set_and_scores_its_pages(
    graph_app: FastAPI, graph_admin: TestClient, vectors: FakeVectorStore, ollama: FakeOllama
) -> None:
    run_id = started(graph_admin, strategy="graph")
    finish(graph_app)

    run = graph_admin.get(f"{RUNS}/{run_id}").json()
    case = graph_admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert (run["strategy"], run["state"], run["completed_cases"]) == ("graph", "completed", 26)
    assert [p["page"] for p in case["retrieved"]] == [1]
    assert COORDINATOR in " ".join(case["retrieved"][0]["text"].split())
    assert (case["precision"], case["recall"]) == (1.0, 1.0)
    assert set(ollama.extraction_models) == {"qwen2.5:7b"}
    assert vectors.records == {}


def test_a_question_that_finds_no_entity_scores_zero_without_failing_the_run(
    graph_app: FastAPI, graph_admin: TestClient
) -> None:
    run_id = started(graph_admin, strategy="graph")
    finish(graph_app)

    case = graph_admin.get(f"{RUNS}/{run_id}/cases/q02").json()
    assert case["retrieved"] == []
    assert (case["recall"], case["hit"]) == (0.0, False)


def test_graph_answers_are_written_by_the_graph_model_and_refuse_when_nothing_was_found(
    graph_app: FastAPI, graph_admin: TestClient
) -> None:
    run_id = started(graph_admin, strategy="graph", with_answers=True)
    finish(graph_app)

    run = graph_admin.get(f"{RUNS}/{run_id}").json()
    found = graph_admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    empty = graph_admin.get(f"{RUNS}/{run_id}/cases/q02").json()
    assert (run["state"], run["answer_model"], run["max_distance"]) == (
        "completed",
        "qwen2.5:7b",
        None,
    )
    assert found["citations_valid"] is True
    assert found["cited_pages"] == [1]
    assert (empty["answer"], empty["refused"]) == (REFUSAL_ANSWER, True)


def test_a_graph_run_fails_clearly_when_the_model_is_down(
    graph_app: FastAPI, graph_admin: TestClient, ollama: FakeOllama
) -> None:
    ollama.extraction_down = True
    run_id = started(graph_admin, strategy="graph")
    finish(graph_app)

    run = graph_admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"]) == ("failed", "model_unavailable")


def test_a_graph_run_fails_when_no_relationship_was_found(
    graph_app: FastAPI, graph_admin: TestClient, ollama: FakeOllama
) -> None:
    ollama.extractions.clear()
    run_id = started(graph_admin, strategy="graph")
    finish(graph_app)

    run = graph_admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["error_code"]) == ("failed", "graph_empty")


def test_a_rerank_run_records_its_scores_and_cut_off(
    ready_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
) -> None:
    ollama = FakeOllama([], tokens=["Fifty metres apart [1]."])
    app = create_app(
        ready_settings.model_copy(update={"rerank_min_score": 0.95}),
        ollama=ollama,
        database=FakeDatabase(),
        vector_store=FakeVectorStore(),
        auth_unit_of_work=store.unit_of_work,
        password_hasher=hasher,
        clock=clock,
        embedder=FakeEmbedder(),
        evaluation_store=InMemoryEvalStore(),
        evaluation_judge=FakeJudge(),
        reranker=FakeReranker(),
    )
    admin = bearer(app, store.add_user("meera.iyer@vnsgu.ac.in", role="admin"))
    run_id = started(admin, strategy="hybrid_rerank", with_answers=True)
    finish(app)

    run = admin.get(f"{RUNS}/{run_id}").json()
    case = admin.get(f"{RUNS}/{run_id}/cases/q01").json()
    assert (run["state"], run["min_rerank_score"]) == ("completed", 0.95)
    assert case["retrieved"][0]["rerank_score"] == 0.1
    assert ollama.calls == []


def test_a_rerank_run_needs_a_reranker(admin: TestClient) -> None:
    response = admin.post(RUNS, json={**SETTINGS, "strategy": "hybrid_rerank"})

    assert response.json()["code"] == "strategy_unavailable"


def test_a_graph_run_can_be_answered_by_the_other_model(
    graph_app: FastAPI, graph_admin: TestClient
) -> None:
    run_id = started(graph_admin, strategy="graph", with_answers=True, answer_model="llama3.2:3b")
    finish(graph_app)

    run = graph_admin.get(f"{RUNS}/{run_id}").json()
    assert (run["state"], run["answer_model"]) == ("completed", "llama3.2:3b")


def test_another_strategy_can_be_answered_by_the_graph_model(
    app: FastAPI, admin: TestClient
) -> None:
    run_id = started(admin, strategy="hybrid", with_answers=True, answer_model="qwen2.5:7b")
    finish(app)

    assert admin.get(f"{RUNS}/{run_id}").json()["answer_model"] == "qwen2.5:7b"


def test_a_run_without_a_chosen_model_uses_its_strategy_default(
    app: FastAPI, admin: TestClient
) -> None:
    run_id = started(admin, strategy="hybrid", with_answers=True)

    assert admin.get(f"{RUNS}/{run_id}").json()["answer_model"] == "llama3.2:3b"


@pytest.mark.parametrize("model", ["mistral:7b", "../../etc/passwd", ""])
def test_only_the_configured_models_may_write_answers(admin: TestClient, model: str) -> None:
    response = admin.post(RUNS, json={**SETTINGS, "with_answers": True, "answer_model": model})

    assert response.status_code == 422


def test_a_model_without_answers_is_refused(admin: TestClient) -> None:
    response = admin.post(RUNS, json={**SETTINGS, "answer_model": "llama3.2:3b"})

    assert response.status_code == 422
