.PHONY: setup setup-api dev test migrate reset-local-db

API_RUN = mise exec -- uv run --project apps/api --locked

setup: setup-api
	mise exec -- pnpm --dir apps/web install --frozen-lockfile

setup-api:
	mise install
	mise exec -- env -u GOROOT go -C apps/api/game mod download
	mise exec -- uv sync --project apps/api --locked

migrate:
	$(API_RUN) python -m infra.db.migrate sqlite

reset-local-db:
	$(API_RUN) python -m infra.db.migrate sqlite --reset

dev: migrate
	$(API_RUN) python -m scripts.dev

test:
	mise exec -- env -u GOROOT go -C apps/api/game test -race ./...
	mise exec -- node --test db/erd/legend.test.mjs
	mise exec -- pnpm --dir apps/web test
	cd apps/api && TEST_GAME=1 TEST_WORKER=1 mise exec -- uv run --locked python -m pytest -q
