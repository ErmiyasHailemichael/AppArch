# Week 09: Caching and Auto-Scaling

FastAPI + Redis (Cache-Aside) on Minikube with a Horizontal Pod Autoscaler.

## Architecture

```mermaid
flowchart LR
    C[Client / k6] --> S[Service: web<br/>load balancing]
    S --> P1[web pod 1]
    S --> P2[web pod 2]
    S -.-> P3[web pods 3-6<br/>added by HPA]
    P1 --> R[(Shared Redis<br/>TTL 60s, LRU)]
    P2 --> R
    P3 -.-> R
    M[metrics-server] --> H[HPA: 50% CPU, 2-6 pods]
    H -.-> S
```

**Cache flow:** read Redis. On a hit, return it (`X-Cache: HIT`). On a miss, run the
500ms query, store it for 60s, and return it (`X-Cache: MISS`). If Redis is down,
serve the data without caching (`X-Cache: BYPASS`).

## Prerequisites

Docker Desktop (running, with at least 4 CPUs and 3.8 GB of memory), Minikube, kubectl.

```bash
brew install minikube kubectl
```

## Run guide

Run these from the project folder.

```bash
# 1. Tests
docker build --target test -t scale-demo:test .
docker run --rm scale-demo:test

# 2. Cluster and metrics server
minikube start --driver=docker --cpus=4 --memory=3072
minikube addons enable metrics-server

# 3. Build and load the image
docker build -t scale-demo:v1 .
minikube image load scale-demo:v1

# 4. Deploy
kubectl apply -f k8s/redis.yaml -f k8s/app.yaml -f k8s/hpa.yaml
kubectl rollout status deploy/redis
kubectl rollout status deploy/web
kubectl get pods
kubectl get hpa web        # wait until the CPU target is a number, not <unknown>
```

### Cache hit vs. miss

In one terminal:

```bash
kubectl port-forward svc/web 8000:80
```

In another:

```bash
curl -i -w '\ntime: %{time_total}s\n' http://localhost:8000/api/data/42   # MISS
curl -i -w '\ntime: %{time_total}s\n' http://localhost:8000/api/data/42   # HIT
kubectl exec deploy/redis -- redis-cli KEYS '*'
kubectl exec deploy/redis -- redis-cli TTL data:42    # repeat to watch it fall
```

`KEYS` is fine for a demo; avoid it on a busy production Redis.

### Load test and scaling

```bash
# Terminal 1
kubectl get hpa web -w
# Terminal 2
kubectl get pods -l app=web -w
# Terminal 3
kubectl apply -f k8s/loadtest/k6.yaml
kubectl logs -f job/k6-load      # once the k6 pod is Running
```

The test lasts 3 minutes. After it ends, keep watching: CPU falls, the HPA waits
through the 60s stabilization window, then returns to 2 pods. Allow a few minutes.

Run it again with `kubectl delete job k6-load`, then apply the file again.

### Clean up

```bash
minikube delete
```

## QA checklist

| Check | Result |
|---|---|
| Unit tests pass | Yes, 5 passed |
| First request: `X-Cache: MISS`, time | MISS, 562ms |
| Second request: `X-Cache: HIT`, time (target under 15ms) | HIT, 7ms |
| Redis key exists and TTL decreases | `data:42`, TTL 41 to 36 |
| Baseline pod count | 2 |
| Peak CPU % and peak pod count | 232% observed, 6 pods |
| k6 failed requests | 0 of 10,192 (p95 latency 1s) |
| Scale-down to 2 pods, time taken | 6 to 4 to 2, about 3 minutes after the test (estimated from pod ages) |
| DevTools shows 200 OK and X-Cache | 200 OK, X-Cache: HIT |
| No crash loops or Redis pool errors | 0 restarts, 0 matching errors in running pods' logs |

### Exact prompt submitted

```text
Act as a senior cloud infrastructure and scalability architect. Build a small but
complete caching and auto-scaling project that runs locally on a Mac using Docker
Desktop and Minikube.

APP (Python FastAPI)
- GET /api/data/{id}: simulates a slow database query (500ms) using the
  Cache-Aside pattern with an external Redis service.
  Hit: return immediately with header X-Cache: HIT.
  Miss: run the query, store it with a 60-second TTL, return X-Cache: MISS.
- GET /api/compute: an uncached, CPU-bound endpoint used to trigger auto-scaling
  (a sleep does not use CPU). Do not block the health check.
- GET /health.
- If Redis is down, serve the data without the cache instead of crashing. Use
  short timeouts and a shared connection pool. No in-process caching.

KUBERNETES
- Manifests for the app Deployment and Service, and for Redis.
- CPU and memory requests and limits on every container.
- Readiness and liveness probes.
- HPA (autoscaling/v2): 50% CPU, min 2, max 6, with explicit scale-up behavior
  and a scale-down stabilization window short enough to show in a video (explain
  the production value too).
- Redis maxmemory with an eviction policy.
- Multi-stage Dockerfile with a non-root user and pinned dependency versions.

TESTING
- A load test that runs against the Kubernetes Service so traffic reaches all
  pods (not kubectl port-forward, which targets a single pod).
- Automated tests for cache miss, cache hit, TTL, and Redis being unavailable.

OUTPUT
- Full file tree and the complete contents of every file.
- Exact commands in order: start Minikube, enable metrics-server, build and load
  the image, deploy, check X-Cache and latency with curl -i, inspect keys and TTL
  with redis-cli, run the load test, watch the HPA, observe scale-down.
- A README with an architecture diagram, run guide, and QA checklist. Leave test
  results blank for me to fill in.
- List your assumptions and anything you have not verified.
```

### Audit (fill in after running)

| Area | What the AI did | Verified? | What I had to fix |
|---|---|---|---|
| External shared Redis | Separate Redis deployment, no in-process cache | Yes, key seen with redis-cli | Nothing |
| TTL | 60s expiry on each key | Yes, TTL counted down | Nothing |
| Resource requests and limits | Set on app, Redis and k6 containers | Yes, HPA read CPU and scaled | Nothing |
| Scale-down stabilization | 60s window, shortened for the demo | Yes, 6 to 4 to 2 pods | Nothing |
| Redis failure handling | Serves data with X-Cache: BYPASS | Unit test only, not tested live | Nothing |
| Load test reaches all pods | k6 targets the Service with new connections | Pods scaled; per-pod traffic not checked | Nothing |
| Local setup | Run guide asked for 4096MB for Minikube | Failed: Docker Desktop had 3916MB | Lowered to 3072MB |

## Assumptions and limits

- Docker driver on a Mac; base images and packages download from the internet.
- Image tags are version tags, not digests. Python dependencies are pinned only at
  the top level.
- No cache stampede protection: simultaneous misses on one key all run the query.
- One Redis pod with no replica or password: a single point of failure, demo only.
- `X-Cache: BYPASS` is an addition for Redis outages.
- CPU numbers depend on the machine. If pods do not scale, raise
  `COMPUTE_ITERATIONS` or the k6 virtual users.
- Tested on an Apple Silicon Mac with 3916MB given to Docker Desktop.
