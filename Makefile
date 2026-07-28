.PHONY: dev dev-backend dev-frontend

dev-backend:
	cd backend && uv run python -m scripts.run_dev

dev-frontend:
	cd frontend && pnpm dev

dev:
	@echo "Run 'make dev-backend' and 'make dev-frontend' in separate terminals"
