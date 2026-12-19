.PHONY: up down logs migrate seed test lint demo-reset prewarm-ai eval-ai

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	docker compose exec backend alembic upgrade head

seed:
	docker compose exec backend python -m app.seed.seed

demo-reset:
	docker compose down -v
	docker compose up -d db
	docker compose up -d --build backend frontend
	@echo "Waiting for backend..."
	sleep 5
	docker compose exec backend alembic upgrade head
	docker compose exec backend python -m app.seed.seed

prewarm-ai:
	docker compose exec backend python -m app.services.ai.prewarm

eval-ai:
	docker compose exec backend python -m app.seed.eval_ai

test:
	docker compose exec backend pytest
	cd frontend && npm test

lint:
	docker compose exec backend ruff check app
	cd frontend && npm run lint

