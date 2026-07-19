.PHONY: setup ui run dev check package clean-ui

setup:
	uv sync --extra dev
	npm --prefix frontend ci
	npm --prefix frontend run build

ui:
	npm --prefix frontend ci
	npm --prefix frontend run build

run:
	test -f frontend/dist/index.html || (echo "Web UI missing; run 'make setup' first" && exit 1)
	CODEX_HOME="$(CURDIR)/.codex" uv run codex-trading serve

dev:
	test -d frontend/node_modules || (echo "Dependencies missing; run 'make setup' first" && exit 1)
	CODEX_HOME="$(CURDIR)/.codex" uv run codex-trading serve & backend=$$!; \
	trap 'kill $$backend 2>/dev/null || true' EXIT INT TERM; \
	npm --prefix frontend run dev

check:
	uv run ruff check .
	uv run pytest -q
	npm --prefix frontend test -- --run
	npm --prefix frontend run build
	uv run python scripts/audit_release.py
	npm --prefix frontend run e2e

package: ui
	rm -rf dist
	uv build
	uv run python scripts/smoke_wheel.py dist/*.whl

clean-ui:
	rm -rf frontend/dist
