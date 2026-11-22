from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import mongo_routes, sql_routes

app = FastAPI(title="Premier League Match Tracker (PostgreSQL + MongoDB)")
app.include_router(sql_routes.router)
app.include_router(mongo_routes.router)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # FastAPI's default is 422; this project's API contract uses 400 for bad input.
    errors = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=400, content={"detail": errors})


@app.get("/health")
def health():
    return {"status": "ok"}
