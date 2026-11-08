import os
import socket
import time

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

START_TIME = time.time()
APP_NAME = os.getenv("APP_NAME", "fastapi-demo")
APP_ENV = os.getenv("APP_ENV", "dev")

app = FastAPI(title=APP_NAME)


def runtime_info() -> dict:
    return {
        "app": APP_NAME,
        "environment": APP_ENV,
        "hostname": socket.gethostname(),  # container ID inside Docker
        "uptime_seconds": round(time.time() - START_TIME, 1),
    }


@app.get("/", response_class=HTMLResponse)
def landing() -> str:
    info = runtime_info()
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>{info['app']}</title></head>
<body style="font-family: sans-serif; max-width: 600px; margin: 3rem auto;">
  <h1>{info['app']}</h1>
  <p>Environment: <b>{info['environment']}</b></p>
  <p>Served by container: <b>{info['hostname']}</b></p>
  <p>Refresh the page to see the container ID change across replicas.</p>
  <p><a href="/healthz">/healthz</a> | <a href="/info">/info</a></p>
</body>
</html>"""


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "healthy"}


@app.get("/info")
def info() -> dict:
    return runtime_info()


from fastapi import Response


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)
