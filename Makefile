.PHONY: help install migrate run test benchmark frontend-build up down logs clean

PYTHON ?= $(shell if [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; elif [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)

help:
	@echo "VIGIL Automation Targets:"
	@echo "  make install         - Install pinned Python dependencies"
	@echo "  make migrate         - Run Alembic database migrations"
	@echo "  make run             - Run end-to-end sample evaluation (< 3 minutes)"
	@echo "  make test            - Run full Pytest suite and frontend TypeScript/Vite build"
	@echo "  make benchmark       - Execute Phase 23 adversarial & 100k scalability benchmarks"
	@echo "  make up              - Build and start full stack via Docker Compose"
	@echo "  make down            - Stop Docker Compose stack"

install:
	$(PYTHON) -m pip install -r requirements.txt

migrate:
	$(PYTHON) -m alembic upgrade head

run:
	$(PYTHON) scripts/evaluate_sample.py

test:
	$(PYTHON) -m pytest -v
	cd frontend && npm run build

benchmark:
	$(PYTHON) scripts/benchmark.py

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

clean:
	rm -rf .pytest_cache frontend/dist
