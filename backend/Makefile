.PHONY: help install install-dev dev run lint format typecheck test clean \
        db-init db-migrate db-upgrade db-downgrade db-reset \
        camoufox-install

PYTHON     := python
UVICORN    := uvicorn
APP        := backend.main:app
PORT       ?= 8000
ENV_FILE   := ../.env

# ─── Default ─────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "  Backend – AI Agent Scraper"
	@echo ""
	@echo "  Setup"
	@echo "    install           Install production dependencies"
	@echo "    install-dev       Install production + dev dependencies"
	@echo "    camoufox-install  Fetch Camoufox browser binaries"
	@echo ""
	@echo "  Run"
	@echo "    dev               Start with auto-reload (development)"
	@echo "    run               Start without auto-reload (production)"
	@echo ""
	@echo "  Code quality"
	@echo "    lint              Run ruff linter"
	@echo "    format            Auto-format with ruff"
	@echo "    typecheck         Run mypy type checker"
	@echo ""
	@echo "  Testing"
	@echo "    test              Run pytest"
	@echo ""
	@echo "  Database"
	@echo "    db-init           Create initial Alembic migration"
	@echo "    db-migrate        Auto-generate a new migration (MSG='...' optional)"
	@echo "    db-upgrade        Apply all pending migrations"
	@echo "    db-downgrade      Revert last migration"
	@echo "    db-reset          Drop everything and re-apply from scratch"
	@echo ""
	@echo "  Misc"
	@echo "    clean             Remove __pycache__, .pyc, dist, build artefacts"
	@echo ""

# ─── Setup ───────────────────────────────────────────────────────────────────

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt

install-dev:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt
	$(PYTHON) -m pip install ruff mypy pytest pytest-asyncio httpx

camoufox-install:
	$(PYTHON) -m camoufox fetch

# ─── Run ─────────────────────────────────────────────────────────────────────

dev:
	$(PYTHON) -m backend.run --reload

run:
	$(PYTHON) -m backend.run

# ─── Code quality ────────────────────────────────────────────────────────────

lint:
	$(PYTHON) -m ruff check .

format:
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m ruff format .

typecheck:
	$(PYTHON) -m mypy . --ignore-missing-imports --exclude migrations

# ─── Testing ─────────────────────────────────────────────────────────────────

test:
	$(PYTHON) -m pytest -v

# ─── Database ────────────────────────────────────────────────────────────────

db-init:
	alembic init migrations

db-migrate:
	alembic revision --autogenerate -m "$(or $(MSG),auto)"

db-upgrade:
	alembic upgrade head

db-downgrade:
	alembic downgrade -1

db-reset:
	alembic downgrade base
	alembic upgrade head

# ─── Clean ───────────────────────────────────────────────────────────────────

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .mypy_cache .ruff_cache dist build *.egg-info
