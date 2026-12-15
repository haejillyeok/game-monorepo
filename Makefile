.PHONY: setup setup-api dev test migrate

API_RUN = mise exec -- uv run --project apps/api --locked

setup: setup-api
	mise exec -- pnpm --dir apps/web install --frozen-lockfile

setup-api:
	mise install
	mise exec -- uv sync --project apps/api --locked

migrate:
	$(API_RUN) python -m infra.db.migrate sqlite

dev: migrate
	$(API_RUN) python -m scripts.dev

test:
	mise exec -- pnpm --dir apps/web test
	cd apps/api && mise exec -- uv run --locked python -m pytest -q

.PHONY: test-d1
test-d1:
	cd apps/api && mise exec -- uv run --locked python -m pytest -q tests/live_d1.py
