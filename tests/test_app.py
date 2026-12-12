import json
import logging
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import LinkStore


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"), student_id="20222022387", base_url="http://testserver")
    return TestClient(app)


def test_health_returns_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["student_id"] == "20222022387"


def test_shorten_and_redirect(client):
    res = client.post("/shorten", json={"url": "https://example.com/docs"})
    assert res.status_code == 201
    data = res.json()
    assert len(data["code"]) == 6 and data["short_url"] == f"http://testserver/r/{data['code']}"
    redir = client.get(f"/r/{data['code']}", follow_redirects=False)
    assert redir.status_code == 307 and redir.headers["location"] == "https://example.com/docs"


def test_stats_increments_clicks(client):
    code = client.post("/shorten", json={"url": "https://example.com"}).json()["code"]
    assert client.get(f"/stats/{code}").json()["clicks"] == 0
    client.get(f"/r/{code}", follow_redirects=False)
    client.get(f"/r/{code}", follow_redirects=False)
    stats = client.get(f"/stats/{code}")
    assert stats.status_code == 200 and stats.json() == {"code": code, "url": "https://example.com", "clicks": 2}


@pytest.mark.parametrize("bad_url", ["javascript:alert(1)", "ftp://files.example.com", "", "not-a-url"])
def test_rejects_invalid_url_scheme(client, bad_url):
    assert client.post("/shorten", json={"url": bad_url}).status_code == 400


def test_unknown_code_returns_404(client):
    assert client.get("/r/noexist", follow_redirects=False).status_code == 404
    assert client.get("/stats/noexist").status_code == 404


def test_duplicate_code_retry(tmp_path):
    store = LinkStore(str(tmp_path / "dup.db"))
    codes = iter(["abc123", "abc123", "xyz789"])
    assert store.create_link("https://example.com/1", code_gen=lambda: next(codes)) == "abc123"
    assert store.create_link("https://example.com/2", code_gen=lambda: next(codes)) == "xyz789"


def test_structured_json_logging(client, caplog):
    with caplog.at_level(logging.INFO, logger="url_shortener"):
        client.get("/r/missing", follow_redirects=False)
    records = [json.loads(r.getMessage()) for r in caplog.records if r.name == "url_shortener"]
    assert any(r["level"] == "warning" and r["student_id"] == "20222022387" and r["code"] == "missing" for r in records)


def test_metrics_endpoint_exposes_counters(client):
    client.get("/health")
    res = client.get("/metrics")
    assert res.status_code == 200 and "http_requests_total" in res.text and "http_request_duration_seconds" in res.text


def test_home_page_serves_html(client):
    res = client.get("/")
    assert res.status_code == 200 and "text/html" in res.headers["content-type"]
    assert "Kısaltmak istediğiniz linki yapıştırın" in res.text and "20222022387" in res.text
