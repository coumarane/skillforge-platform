from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import login


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient, title: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"order-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": title,
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def _template(client: TestClient, version_ids: list[str], *, randomize: bool) -> str:
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "Order screen", "durationSeconds": 1800, "randomizeOrder": randomize},
    )
    assert template.status_code == 200, template.text
    for version_id in version_ids:
        added = client.post(
            f"/api/v1/assessments/{template.json()['id']}/items",
            json={"challengeVersionId": version_id, "weight": 1},
        )
        assert added.status_code == 200, added.text
    event = client.post(
        "/api/v1/events",
        json={"assessmentId": template.json()["id"], "title": "Order screen", **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def _start(client: TestClient, event_id: str) -> list[str]:
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"order-{uuid4().hex[:8]}@example.test", "displayName": "Order"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    return [item["title"] for item in view.json()["items"]]


def test_randomized_order_can_differ_and_stays_stable_on_reload(client: TestClient) -> None:
    versions = [_publish_choice(client, title) for title in ("Alpha", "Bravo", "Charlie")]
    login(client, "recruiter@acme.test")
    event_id = _template(client, versions, randomize=True)
    orders: set[tuple[str, ...]] = set()
    first_attempt_order: list[str] | None = None
    first_attempt_id: str | None = None
    for _ in range(8):
        login(client, "recruiter@acme.test")
        invited = client.post(
            "/api/v1/invitations",
            json={"eventId": event_id, "email": f"order-{uuid4().hex[:8]}@example.test", "displayName": "Order"},
        )
        assert invited.status_code == 200, invited.text
        client.cookies.clear()
        client.headers.pop("x-csrf-token", None)
        redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
        assert redeemed.status_code == 200, redeemed.text
        client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
        started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
        assert started.status_code == 200, started.text
        view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
        order = [item["title"] for item in view.json()["items"]]
        orders.add(tuple(order))
        if first_attempt_order is None:
            first_attempt_order = order
            first_attempt_id = started.json()["attemptId"]
            reloaded = client.get(f"/api/v1/attempts/{first_attempt_id}")
            assert [item["title"] for item in reloaded.json()["items"]] == first_attempt_order
    assert first_attempt_order is not None
    assert len(orders) >= 2


def test_fixed_order_follows_the_template(client: TestClient) -> None:
    versions = [_publish_choice(client, title) for title in ("Alpha", "Bravo")]
    login(client, "recruiter@acme.test")
    event_id = _template(client, versions, randomize=False)
    assert _start(client, event_id) == ["Alpha", "Bravo"]
