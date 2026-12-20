import io
import json
import logging

from fastapi.testclient import TestClient

from skillforge.logs import JsonFormatter, outbox_failure
from skillforge.main import app


def _capture(service: str = "api") -> tuple[logging.Handler, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(service))
    logging.getLogger().addHandler(handler)
    return handler, stream


def _lines(stream: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def test_each_request_writes_one_json_access_line_with_the_route_template():
    handler, stream = _capture()
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/organizations/00000000-0000-0000-0000-000000000000?code=secret-code", headers={"x-correlation-id": "corr-1"})
    finally:
        logging.getLogger().removeHandler(handler)
    access = [line for line in _lines(stream) if line.get("message") == "request"]
    assert len(access) == 1
    line = access[0]
    assert {"timestamp", "level", "message", "service", "correlation_id", "method", "route", "status", "duration_ms"} <= set(line)
    assert line["service"] == "api"
    assert line["correlation_id"] == "corr-1"
    assert line["route"] == "/api/v1/organizations/{organization_id}"
    assert line["status"] == response.status_code
    assert "secret-code" not in stream.getvalue()


def test_a_refused_csrf_request_is_still_logged():
    handler, stream = _capture()
    try:
        with TestClient(app) as client:
            assert client.post("/api/v1/me/organization", json={}).status_code == 403
    finally:
        logging.getLogger().removeHandler(handler)
    statuses = [line["status"] for line in _lines(stream) if line.get("message") == "request"]
    assert statuses == [403]


def test_outbox_failure_logs_the_exception_class_never_its_text():
    handler, stream = _capture("worker")
    try:
        outbox_failure(
            event_type="notification.invitation",
            message_id="m-1",
            organization_id="o-1",
            attempts=2,
            error=RuntimeError("could not send to someone@example.test token=abc"),
        )
    finally:
        logging.getLogger().removeHandler(handler)
    (line,) = _lines(stream)
    assert line["error_type"] == "RuntimeError"
    assert line["attempts"] == 2
    assert line["service"] == "worker"
    assert "someone@example.test" not in stream.getvalue()
    assert "token=abc" not in stream.getvalue()


def test_fields_outside_the_allow_list_are_dropped():
    record = logging.LogRecord("skillforge", logging.INFO, __file__, 1, "x", None, None)
    record.email = "someone@example.test"
    record.status = 200
    line = json.loads(JsonFormatter("api").format(record))
    assert "email" not in line
    assert line["status"] == 200


def test_library_message_arguments_are_not_rendered():
    record = logging.LogRecord("celery.app.trace", logging.INFO, __file__, 1, "Task %(name)s succeeded: %(return_value)s", None, None)
    record.args = {"name": "skillforge.x", "return_value": "secret-result"}
    line = json.loads(JsonFormatter("worker").format(record))
    assert "secret-result" not in json.dumps(line)
