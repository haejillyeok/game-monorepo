FROM rust:1.91.1-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/src/target \
    cargo build --release --locked && cp target/release/game-api /bin/game-api

FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.15.2-slim AS assets
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY bootstrap bootstrap
COPY storage storage
COPY domains domains
COPY main.py config.py build_assets.py ./
RUN .venv/bin/python build_assets.py

FROM debian:bookworm-slim
WORKDIR /app
COPY --from=assets /app/assets ./assets
COPY --from=build /bin/game-api /usr/local/bin/game-api
ENV API_HOST=0.0.0.0
EXPOSE 8000
CMD ["game-api"]
