FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.15.2-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 MALLOC_ARENA_MAX=2 UVICORN_WS_PER_MESSAGE_DEFLATE=false UVICORN_TIMEOUT_KEEP_ALIVE=30
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN /app/.venv/bin/python -m domains.word_chain.noun_index
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
