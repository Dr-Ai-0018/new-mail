.PHONY: dev dev-backend dev-frontend

dev-backend:
	cd backend && uv run python -m app.bootstrap_db && uv run uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && pnpm dev

dev:
	@echo "Run 'make dev-backend' and 'make dev-frontend' in separate terminals"
