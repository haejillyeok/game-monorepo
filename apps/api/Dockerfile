FROM golang:1.26.1-bookworm AS game
WORKDIR /src
COPY game/go.mod game/go.sum ./
RUN go mod download
COPY game/ ./
ARG GAME_BUILD_TAGS=""
RUN --mount=type=cache,target=/root/.cache/go-build CGO_ENABLED=1 go build -tags="$GAME_BUILD_TAGS" -trimpath -ldflags="-s -w" -o /bin/game .

FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.15.2-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV GAME_SINGLE_CPU=1 GOMAXPROCS=1 GOGC=200 GOMEMLIMIT=64MiB PYTHONDONTWRITEBYTECODE=1 MALLOC_ARENA_MAX=2 UVICORN_WS_PER_MESSAGE_DEFLATE=false UVICORN_TIMEOUT_KEEP_ALIVE=30
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN /app/.venv/bin/python -m domains.word_chain.noun_index
EXPOSE 8000
COPY --from=game /bin/game /usr/local/bin/game
CMD ["/app/.venv/bin/python", "-S", "bootstrap/container.py"]
