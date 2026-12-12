# URL Shortener

[![CI/CD Pipeline](https://github.com/bertan1262/URL-Shortener/actions/workflows/ci.yml/badge.svg)](https://github.com/bertan1262/URL-Shortener/actions/workflows/ci.yml)

**Course:** ESOF401 — Software Deployment and Maintenance (Final)

A lightweight, container-first URL shortener built with **FastAPI**, **SQLite**, **Docker**, **GitHub Actions (GHCR)**, **Prometheus + Grafana**, and **Grafana Loki**.

---

## Architecture

```mermaid
flowchart LR
    U["User / Traffic Script\n(Browser UI or Python)"] -->|HTTP :8080| API["FastAPI App\n(/, /shorten, /r/{code},\n/health, /metrics)"]
    API -->|SQLite I/O| DB[("SQLite DB\n/app/data/shortener.db")]
    PROM["Prometheus (:19090)\nAlerts + Scrape 5s"] -->|GET /metrics| API
    API -->|JSON Logs\n/app/logs/app.log| PT["Promtail"]
    PT -->|Push Streams| LOKI["Grafana Loki\n(:13100)"]
    GRAF["Grafana (:13000)\nProvisioned Dashboard"] -->|PromQL| PROM
    GRAF -->|LogQL| LOKI
    GHA["GitHub Actions\n(build -> test -> package)"] -->|Push Image| GHCR["GitHub Container Registry\nghcr.io/bertan1262/url-shortener"]
```

---

## Implemented Endpoints

| Method & Path | Purpose | Observability Behavior |
| :--- | :--- | :--- |
| `GET /` | Minimal dark/light-mode web UI for shortening links | Served directly by FastAPI (`app/index.html`) |
| `GET /health` | Service health status | `info` structured JSON log (`health_check`) |
| `GET /metrics` | Prometheus exposition endpoint | Scraped every 5s by Prometheus |
| `POST /shorten` | Validates `http`/`https` URL and creates a 6-char code | `info` (`link_created`) on `201`; `warning` (`invalid_url`) on `400`; `error` on `500` |
| `GET /r/{code}` | Increments click counter and redirects (`307`) | `info` (`link_redirected`) on `307`; `warning` (`link_not_found`) on `404` |
| `GET /stats/{code}` | Returns target URL and total clicks | `warning` (`stats_not_found`) on `404` |

---

## Quick Start (Docker Compose)

1. *(Optional)* Copy `.env.example` to `.env` to customize ports or Grafana credentials:

```bash
cp .env.example .env
```

2. Start the 5-service stack (`app`, `prometheus`, `loki`, `promtail`, `grafana`):

```bash
docker compose up -d --build
```

3. Generate normal and invalid/error traffic:

```bash
python scripts/generate_traffic.py
```

4. Open the services in your browser:

| Service | URL | Credentials |
| :--- | :--- | :--- |
| Web UI | http://localhost:8080 | - |
| Swagger API Docs | http://localhost:8080/docs | - |
| Prometheus Targets & Alerts | http://localhost:19090/targets and http://localhost:19090/alerts | - |
| Grafana Dashboard | http://localhost:13000 (`ESOF401` folder) | `admin` / `change_me_local` (or `.env`) |
| Loki API | http://localhost:13100 | - |

5. Stop all containers when finished:

```bash
docker compose down
```

---

## Useful Monitoring & Log Queries

- **Prometheus PromQL:**
  - Request rate: `sum by (path, status) (rate(http_requests_total[1m]))`
  - 95th percentile latency: `histogram_quantile(0.95, sum by (le, path) (rate(http_request_duration_seconds_bucket[1m])))`
  - 4xx / 5xx error count: `sum(http_requests_total{status=~"4..|5.."}) or vector(0)`
- **Grafana Loki LogQL:**
  - All app logs: `{job="url-shortener"}`
  - Warnings only: `{job="url-shortener", level="warning"}`
  - Filter by event: `{job="url-shortener", level="warning"} |= "invalid_url"`

---

## Tool Choices

| Phase | Chosen Tool | Why over Alternative |
| :--- | :--- | :--- |
| **Packaging** | Docker & Compose | Runs the API and full observability stack identically across laptops and CI with a single command (`docker compose up`), avoiding host setup drift. |
| **CI/CD** | GitHub Actions | Zero-infrastructure YAML pipeline (`.github/workflows/ci.yml`) native to GitHub with built-in GHCR authentication, avoiding a self-hosted Jenkins server. |
| **Monitoring** | Prometheus + Grafana | Pull-based `/metrics` scraping and provisioned dashboards/alerts run lightly in low memory while following cloud-native standards. |
| **Logging (Bonus)** | Grafana Loki + Promtail | Indexes metadata labels (`level`, `event`, `student_id`) instead of full-text documents, fitting comfortably within 8 GB RAM compared to ELK Stack or Graylog. |

---

## Running Tests Locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v
```
