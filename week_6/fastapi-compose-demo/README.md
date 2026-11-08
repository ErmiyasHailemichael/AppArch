# FastAPI Container Orchestration Demo (Docker Compose)

A small Python FastAPI app, packaged as an OCI container image and orchestrated with Docker Compose as 3 replicas. Built for AD371 (Application Architecture), Week 6: Containerization, Image Optimization, and Orchestration Deployment.

## Architecture Overview

- **App:** FastAPI served by Uvicorn. Endpoints:
  - `/` landing page that shows the container hostname
  - `/healthz` health check (`{"status":"healthy"}`)
  - `/info` runtime metadata (app, environment, hostname, uptime)
  - `/favicon.ico` returns 204 (see audit)
- **Image:** multi-stage build on `python:3.12-slim`. Stage 1 builds a virtualenv, stage 2 copies only the venv and the app code.
- **Orchestration:** Docker Compose, 3 replicas of one `web` service, CPU/memory limits, a healthcheck, a restart policy and an `.env` file.
- **Final image:** `fastapi-demo:1.0`, 275 MB on disk / 59.6 MB content size.

```
 browser / curl
      |
      +--> localhost:8000-8010  --> web replica 1 (container, non-root, 256M limit)
      +--> (Compose assigns      --> web replica 2
      |     one port per         --> web replica 3
      |     replica)
```

## Prerequisites

- Docker Desktop (Docker Engine + Compose v2) installed and **running**

## Run Guide

```bash
# 1. Build the image
docker compose build

# 2. Start the stack (3 replicas)
docker compose up -d

# 3. Check status (wait for "healthy") and find assigned ports
docker compose ps

# 4. Access the app (use a port shown by `docker compose ps`)
curl -i http://localhost:8000/
curl http://localhost:8000/healthz
curl http://localhost:8000/info

# 5. Tear down
docker compose down
```

Scale to a different replica count:

```bash
docker compose up -d --scale web=4
```

## AI Disclosure & Prompt Appendix

**AI tool used:** Claude (Anthropic).

**Exact prompt submitted:**

```
Act as a senior DevOps engineer. Build me a small Python FastAPI web app
and containerize it using Docker Compose.

Include:
- Dockerfile: multi-stage build, pinned slim base image, non-root user,
  dependency files copied before source code (for layer caching)
- docker-compose.yml: 3 replicas, CPU/memory limits, healthcheck,
  restart policy, and a .env file (no secrets in the Dockerfile)
- App: a landing page, /healthz endpoint, and an endpoint showing
  hostname and uptime

Give me the full files plus the commands to build, run, scale to 3,
kill one container, and tear down.
```

### What the AI produced correctly

- Multi-stage Dockerfile; the final stage contains no build tooling
- `requirements.txt` copied and installed **before** the app source (layer caching)
- Explicit non-root user (`USER app`, UID 999)
- Slim, pinned base image tag (`python:3.12-slim`)
- No secrets in the Dockerfile; configuration comes from `.env`
- Compose file with 3 replicas, CPU/memory limits and a working healthcheck
  (using Python's standard library, since slim images have no `curl`)
- `.dockerignore` and `.gitignore` (keeps `.env` out of Git)

### What I verified and had to fix

1. **Self-healing did not work as the AI described.** The AI's Compose file used `restart: unless-stopped`, and its instructions said to test with `docker kill`. When I ran `docker kill` on a replica, it stayed `Exited (137)` and was never restarted, even after changing the policy to `restart: always`. Docker treats `docker kill` as a manual stop, so the restart policy does not apply. **Fix:** I changed the policy to `restart: always` and simulated a real crash by sending SIGTERM to the app process from inside the container (`docker exec <container> sh -c 'kill -TERM 1'`). Docker then restarted the container (`RestartCount=1`) and it returned to `healthy`.
2. **Missing `/favicon.ico` route caused a browser error.** The AI's app returned 404 for `/favicon.ico`, which showed as a red error in the DevTools Network and Console tabs. **Fix:** added a `/favicon.ico` route that returns `204 No Content`. After rebuilding, the Console in an Incognito window shows "No issues".
3. **Tag-based pinning is not immutable.** The base image is pinned by tag (`3.12-slim`), but tags move. Between my first build and my rebuild, the tag resolved to a different digest. For true reproducibility, the base should be pinned by digest (`python:3.12-slim@sha256:...`). I left the tag for readability and documented this trade-off.
4. **Replica ports can change after a restart.** Compose assigns host ports from a range (`8000-8010`), so a restarted container may get a different host port. In production this would be solved by a reverse proxy/load balancer in front of the replicas.

## QA Checklist Summary

- [x] **1. Container image & build verification**
  - Image builds cleanly with no warnings or errors (first build 23.5 s; rebuild after touching the source 1.1 s, with every dependency layer `CACHED`)
  - `docker images fastapi-demo`: tag `fastapi-demo:1.0`, 275 MB disk / 59.6 MB content
  - `docker compose exec web whoami` prints `app`; `docker compose top` shows UID `999` (not root)
- [x] **2. Functional & endpoint testing**
  - `curl -i /` returns `HTTP/1.1 200 OK`
  - `/healthz` returns `{"status":"healthy"}`
  - The page and `/info` show a different container hostname per replica
- [x] **3. Orchestration & resilience testing**
  - Scaling: scaled from 3 to 4 replicas with `docker compose up -d --scale web=4`; all became `healthy`; scaled back to 3
  - Resource limits: `docker stats` shows a `256MiB` memory limit per container (about 33 MiB in use)
  - Self-healing: crashed a container from inside; Docker restarted it automatically (`RestartCount=1`) and it returned to `(healthy)`
- [x] **4. Browser console & health check status**
  - DevTools Network: `GET /` returns `200 OK` from `uvicorn`
  - DevTools Console (Incognito): no errors, "No issues" (after the favicon fix)

## Trade-offs of Containerization

- **Gains:** portability, a repeatable environment across dev and prod, fast startup and cheap scaling compared to VMs
- **Costs:** orchestration complexity (restart, port and health behavior needed real testing), image management (base image drift, size) and a shared-kernel security boundary