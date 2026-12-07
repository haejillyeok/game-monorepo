.PHONY: setup dev test

setup:
	mise install
	mise exec -- pnpm --dir apps/web install --frozen-lockfile
	cd apps/api && mise exec -- uv sync --locked

dev:
	mise exec -- python scripts/dev.py

test:
	mise exec -- pnpm --dir apps/web test
	cd apps/api && mise exec -- uv run --locked python -m pytest -q
