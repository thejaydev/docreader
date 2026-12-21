from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import API
from tests.api.test_projects import PROJECTS, create, owner  # noqa: F401  (fixture)

SETTINGS_KEYS = {
    "chunk_size",
    "chunk_overlap",
    "top_k",
    "temperature",
    "settings_version",
    "updated_at",
}


@pytest.fixture
def settings_url(owner: TestClient) -> str:  # noqa: F811
    return f"{PROJECTS}/{create(owner)['id']}/settings"


def test_the_settings_and_the_allowed_limits_can_be_read(
    owner: TestClient,  # noqa: F811
    settings_url: str,
) -> None:
    settings = owner.get(settings_url).json()
    defaults = owner.get(f"{API}/settings/defaults").json()

    assert set(settings) == SETTINGS_KEYS
    assert settings["settings_version"] == 1
    assert defaults == {
        "defaults": {"chunk_size": 800, "chunk_overlap": 120, "top_k": 4, "temperature": 0.1},
        "limits": {
            "chunk_size": {"min": 200, "max": 2000},
            "chunk_overlap": {"min": 0, "max_share_of_chunk_size": 0.5},
            "top_k": {"min": 1, "max": 10},
            "temperature": {"min": 0.0, "max": 1.0},
        },
        "strategies": ["simple", "hybrid", "agentic", "graph"],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"chunk_size": 240},
        {"chunk_size": 2000},
        {"chunk_overlap": 0},
        {"chunk_overlap": 400},
        {"top_k": 1},
        {"top_k": 10},
        {"temperature": 0},
        {"temperature": 1},
        {"chunk_size": 200, "chunk_overlap": 100},
    ],
)
def test_values_at_the_limits_are_accepted(
    owner: TestClient,  # noqa: F811
    settings_url: str,
    change: dict[str, Any],
) -> None:
    response = owner.patch(settings_url, json=change)

    assert response.status_code == 200
    assert {key: response.json()[key] for key in change} == change


@pytest.mark.parametrize(
    "body",
    [
        '{"chunk_size": 199}',
        '{"chunk_size": 2001}',
        '{"chunk_overlap": -1}',
        '{"chunk_overlap": 401}',
        '{"top_k": 0}',
        '{"top_k": 11}',
        '{"top_k": 2.5}',
        '{"top_k": true}',
        '{"top_k": "4"}',
        '{"temperature": -0.1}',
        '{"temperature": 1.1}',
        '{"temperature": NaN}',
        '{"temperature": Infinity}',
        '{"top_k": null}',
        '{"settings_version": 9}',
        "{}",
    ],
)
def test_invalid_settings_are_rejected_and_nothing_changes(
    owner: TestClient,  # noqa: F811
    settings_url: str,
    body: str,
) -> None:
    before = owner.get(settings_url).json()

    response = owner.patch(settings_url, content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422, response.text
    assert owner.get(settings_url).json() == before


def test_shrinking_the_chunk_size_below_twice_the_saved_overlap_is_rejected(
    owner: TestClient,  # noqa: F811
    settings_url: str,
) -> None:
    response = owner.patch(settings_url, json={"chunk_size": 239, "top_k": 8})

    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == "body.chunk_overlap"
    assert owner.get(settings_url).json()["top_k"] == 4


def test_the_version_goes_up_only_when_a_value_changes(
    owner: TestClient,  # noqa: F811
    settings_url: str,
) -> None:
    unchanged = owner.patch(settings_url, json={"top_k": 4}).json()
    changed = owner.patch(settings_url, json={"top_k": 6}).json()

    assert (unchanged["settings_version"], changed["settings_version"]) == (1, 2)
