import json
import logging
import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    db_file = tmp_path / "test.db"
    app = create_app(db_path=str(db_file), student_id="20222022387", base_url="http://testserver")
    return TestClient(app)


def test_health_returns_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["student_id"] == "20222022387"


def test_shorten_and_redirect(client):
    res = client.post("/shorten", json={"url": "https://example.com/docs"})
    assert res.status_code == 201
    data = res.json()
    assert len(data["code"]) == 6
    assert data["short_url"] == f"http://testserver/r/{data['code']}"

    redir = client.get(f"/r/{data['code']}", follow_redirects=False)
    assert redir.status_code == 307
    assert redir.headers["location"] == "https://example.com/docs"


def test_stats_increments_clicks(client):
    code = client.post("/shorten", json={"url": "https://example.com"}).json()["code"]
    assert client.get(f"/stats/{code}").json()["clicks"] == 0

    client.get(f"/r/{code}", follow_redirects=False)
    client.get(f"/r/{code}", follow_redirects=False)

    stats = client.get(f"/stats/{code}")
    assert stats.status_code == 200
    assert stats.json() == {
        "code": code,
        "url": "https://example.com",
        "clicks": 2,
    }


@pytest.mark.parametrize("bad_url", ["javascript:alert(1)", "ftp://files.example.com", "", "not-a-url"])
def test_rejects_invalid_url_scheme(client, bad_url):
    res = client.post("/shorten", json={"url": bad_url})
    assert res.status_code == 400


def test_unknown_code_returns_404(client):
    assert client.get("/r/noexist", follow_redirects=False).status_code == 404
    assert client.get("/stats/noexist").status_code == 404


def test_duplicate_code_retry(tmp_path):
    from app.store import LinkStore

    store = LinkStore(str(tmp_path / "dup.db"))
    codes = iter(["abc123", "abc123", "xyz789"])
    first = store.create_link("https://example.com/1", code_gen=lambda: next(codes))
    second = store.create_link("https://example.com/2", code_gen=lambda: next(codes))
    assert first == "abc123"
    assert second == "xyz789"


def test_structured_json_logging(client, caplog):
    with caplog.at_level(logging.INFO, logger="url_shortener"):
        client.get("/r/missing", follow_redirects=False)

    records = [json.loads(r.getMessage()) for r in caplog.records if r.name == "url_shortener"]
    assert any(r["level"] == "warning" and r["student_id"] == "20222022387" and r["code"] == "missing" for r in records)


def test_metrics_endpoint_exposes_counters(client):
    client.get("/health")
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "http_requests_total" in res.text
    assert "http_request_duration_seconds" in res.text

