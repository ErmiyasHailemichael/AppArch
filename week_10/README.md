# Week 10: Telemetry, Observability Pipelines, and Actionable Alerting

A small FastAPI service instrumented with structured JSON logs, Prometheus metrics, and alert rules, run with Docker Compose.

## Observability Topology

```
 curl / browser
       |
       v
+---------------------+   JSON logs (stdout)   +----------------------+
|  FastAPI app :8010  | ---------------------> |  docker compose logs |
|  /api/fast          |                        +----------------------+
|  /api/slow          |
|  /api/error         |   /metrics (scraped every 5s)
|  /metrics           | <---------------------+
+---------------------+                       |
                                   +----------------------+
                                   | Prometheus :9090     |
                                   | alerts.yml:          |
                                   |  HighErrorRate       |
                                   |  HighLatency         |
                                   +----------------------+
```

## Prerequisites and Run Guide

Requires Docker and Docker Compose.

```
cd week_10
docker compose up -d --build
```

- App: http://localhost:8010 (host port 8010 avoids a conflict with other local containers)
- Metrics: http://localhost:8010/metrics
- Prometheus targets: http://localhost:9090/targets
- Prometheus alerts: http://localhost:9090/alerts

Trigger the synthetic error load (about 2 minutes of mostly-500 traffic):

```
for i in $(seq 1 600); do curl -s -o /dev/null localhost:8010/api/error; sleep 0.2; done
```

Watch `HighErrorRate` move from INACTIVE to PENDING to FIRING on the Alerts page.

Stop everything with `docker compose down`.

## Design Notes

- Logs: one JSON object per request with `timestamp`, `level`, `method`, `path`, `route`, `status_code`, `duration_ms`, and `correlationId`. Errors log at ERROR level with a `stack_trace` field.
- Metrics: `http_requests_total` (method, route, status_code), `http_request_duration_seconds` histogram (buckets 0.05 to 5s), and `http_requests_in_progress` gauge.
- The `route` label uses the route template, never the raw URL, so label cardinality stays bounded.
- Alerts are symptom-based: 5xx ratio above 5% and p95 latency above 500ms, each sustained for 30s.

## AI Disclosure and Prompt Appendix

**AI tool used:** Claude .

**Exact prompt submitted:**

```
Act as a senior SRE. Build a Python FastAPI app with Prometheus monitoring in Docker Compose.

App:
- Structured JSON logs (timestamp, level, method, path, status, request ID). Errors log a full stack trace.
- /metrics via prometheus_client: request counter (method, route, status), duration histogram, active requests gauge.
- Endpoints: GET /api/fast (instant 200), GET /api/slow (800ms delay), GET /api/error (intermittent 500).

Infrastructure:
- Prometheus scraping /metrics every 5s.
- alerts.yml with HighErrorRate (5xx above 5% over 1 minute) and HighLatency (p95 above 500ms).
- Dockerfile and docker-compose.yml.

Give me all code and config files.
```

**What the AI got right:** structured JSON logs with correlation IDs and stack traces on errors; a Prometheus histogram (not an average) for latency; a bounded `route` label using the route template; symptom-based alerts (error ratio and p95) instead of CPU thresholds.

**Flaws I found and how I handled them:**

1. **Scrape noise (fixed).** The middleware logged and counted every Prometheus scrape of `/metrics`. That filled the logs with a line every 5 seconds and inflated total traffic, which dilutes the error-ratio alert. I added an early return so `/metrics` is skipped by the logging and metrics middleware.
2. **Plain-text Uvicorn startup logs (documented, not fixed).** Uvicorn's own startup lines (for example "Uvicorn running on ...") are plain text, not JSON. They appear only at startup, and access logging is already disabled with `--no-access-log`. A full fix would pass a JSON `--log-config` to Uvicorn.
3. **Port conflict (environment).** The default host port 8000 was already taken by other local containers, so I mapped the app to 8010.

## QA Test Summary

- [x] 1. Structured logging: `/api/fast` and `/api/slow` return valid JSON logs with timestamp, level, route, status_code, and a distinct correlationId. `/api/error` logs an ERROR entry with a full stack trace.
- [x] 2. Metrics and scrape health: `/metrics` exposes TYPE/HELP lines, counters, and histogram buckets. The Prometheus target `app:8000` is UP.
- [x] 3. Alert lifecycle: an error loop against `/api/error` moved `HighErrorRate` from INACTIVE to PENDING to FIRING.
- [x] 4. Browser console: DevTools Network tab shows 200 and 500 responses (shown in the video). No Grafana dashboard was used.
