# ---------- Stage 1: builder ----------
# Installs dependencies into a virtualenv so the final image needs no pip/build tools.
FROM python:3.12-slim AS builder

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy ONLY the dependency file first so this layer is cached
# until requirements.txt changes (layer caching).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Create an explicit non-root user
RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app

# Bring in only the installed packages from the builder stage
COPY --from=builder /opt/venv /opt/venv

# App source is copied LAST so code edits don't invalidate the dependency layer
COPY --chown=app:app app/ ./app/

USER app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
