# =============================================================================
# BeeVision — Makefile
# Common developer tasks. All commands run inside Docker unless noted.
# =============================================================================

.PHONY: help up down build restart logs shell \
        migrate migrations collectstatic \
        test test-smoke lint typecheck audit \
        tailwind tailwind-watch \
        superuser createsuperuser \
        worker beat celery-inspect \
        clean nuke

# Default target
.DEFAULT_GOAL := help

# Docker Compose executable
DC = docker compose

# Django service name in docker-compose.yml
WEB = web

# Python inside the container
PY = $(DC) exec $(WEB) python

# Django management command
MANAGE = $(PY) manage.py

# =============================================================================
# Help
# =============================================================================
help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "  Run \`make <target>\` to execute a command."

# =============================================================================
# Docker lifecycle
# =============================================================================
up: ## Start all services (builds images if needed)
	$(DC) up --build -d
	@echo "\n  Services started. Web: http://localhost  Health: http://localhost/health/\n"

down: ## Stop all services and remove containers
	$(DC) down

build: ## Rebuild Docker images without cache
	$(DC) build --no-cache

restart: ## Restart all services
	$(DC) restart

logs: ## Tail logs from all services (Ctrl+C to stop)
	$(DC) logs -f

logs-web: ## Tail logs from the web service only
	$(DC) logs -f $(WEB)

logs-worker: ## Tail logs from the Celery worker
	$(DC) logs -f celery_worker

# =============================================================================
# Django management
# =============================================================================
shell: ## Open a Django shell inside the web container
	$(MANAGE) shell_plus --ipython

bash: ## Open a bash shell inside the web container
	$(DC) exec $(WEB) bash

migrate: ## Run database migrations
	$(MANAGE) migrate --no-input

migrations: ## Create new migrations (usage: make migrations app=cameras)
	$(MANAGE) makemigrations $(app)

showmigrations: ## Show migration status
	$(MANAGE) showmigrations

collectstatic: ## Collect static files
	$(MANAGE) collectstatic --no-input --clear

superuser: ## Create a Django superuser interactively
	$(MANAGE) createsuperuser

check: ## Run Django system checks
	$(MANAGE) check --deploy 2>/dev/null || $(MANAGE) check

# =============================================================================
# Testing
# =============================================================================
test: ## Run the full test suite with coverage
	$(DC) exec $(WEB) pytest --cov=beevision --cov-report=term-missing $(args)

test-smoke: ## Run smoke tests only (fast CI gate)
	$(DC) exec $(WEB) pytest -m smoke -v

test-unit: ## Run unit tests only (no DB)
	$(DC) exec $(WEB) pytest -m unit -v

test-fast: ## Run tests excluding slow ones
	$(DC) exec $(WEB) pytest -m "not slow" -q

# Run tests locally without Docker (requires local venv + test DB)
test-local: ## Run tests locally without Docker
	DJANGO_SETTINGS_MODULE=beevision.config.settings.test \
	pytest --cov=beevision --cov-report=term-missing $(args)

# =============================================================================
# Code quality
# =============================================================================
lint: ## Run ruff linter (check only)
	$(DC) exec $(WEB) ruff check beevision tests

lint-fix: ## Run ruff linter and auto-fix safe issues
	$(DC) exec $(WEB) ruff check --fix beevision tests

format: ## Run ruff formatter
	$(DC) exec $(WEB) ruff format beevision tests

format-check: ## Check formatting without modifying files
	$(DC) exec $(WEB) ruff format --check beevision tests

typecheck: ## Run mypy type checker
	$(DC) exec $(WEB) mypy beevision

audit: ## Run pip-audit security scan on installed packages
	$(DC) exec $(WEB) pip-audit -r requirements/production.txt

bandit: ## Run bandit SAST scan
	$(DC) exec $(WEB) bandit -r beevision -x beevision/apps/*/tests

# Run all quality checks in sequence (use in CI)
ci-checks: lint format-check typecheck ## Run lint + format-check + typecheck (CI gate)

# =============================================================================
# Tailwind CSS
# =============================================================================
tailwind: ## Build Tailwind CSS (requires tailwindcss CLI on PATH)
	tailwindcss \
	  -i beevision/static/css/src/input.css \
	  -o beevision/static/css/main.css \
	  --minify
	@echo "  Tailwind built → beevision/static/css/main.css"

tailwind-watch: ## Watch and rebuild Tailwind CSS on template changes
	tailwindcss \
	  -i beevision/static/css/src/input.css \
	  -o beevision/static/css/main.css \
	  --watch

# =============================================================================
# Celery helpers
# =============================================================================
worker: ## Start a Celery worker interactively (outside Docker)
	celery -A beevision.config.celery worker --loglevel=info

beat: ## Start Celery beat interactively (outside Docker)
	celery -A beevision.config.celery beat --loglevel=info \
	  --scheduler django_celery_beat.schedulers:DatabaseScheduler

celery-inspect: ## Inspect active Celery workers
	$(DC) exec celery_worker celery -A beevision.config.celery inspect active

# =============================================================================
# Cleanup
# =============================================================================
clean: ## Remove Python caches and test artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
	find . -type f -name "*.pyc" -delete 2>/dev/null; true
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage coverage.xml

nuke: ## Stop containers and delete ALL volumes (DESTRUCTIVE — loses all DB data)
	@echo "WARNING: This will delete all Docker volumes including the database."
	@read -p "Type 'yes' to confirm: " confirm && [ "$$confirm" = "yes" ] \
	  || (echo "Aborted." && exit 1)
	$(DC) down -v
	@echo "All volumes deleted."

# =============================================================================
# Production deployment targets
# =============================================================================
deploy: ## Deploy to production (requires .env with production values)
	@./scripts/deploy.sh

deploy-skip-tests: ## Deploy to production without smoke tests (emergency use only)
	@./scripts/deploy.sh --skip-tests

rollback: ## Roll back to the previous deployed image
	@./scripts/deploy.sh --rollback

smoke-test: ## Run smoke tests against the running production environment
	@./scripts/smoke_test.sh

deployment-status: ## Show current deployment status and service health
	@./scripts/check_deployment.sh

prod-up: ## Start production stack (after first-time setup)
	docker compose -f docker-compose.prod.yml up -d

prod-down: ## Stop production stack
	docker compose -f docker-compose.prod.yml down

prod-logs: ## Tail production logs
	docker compose -f docker-compose.prod.yml logs -f

prod-migrate: ## Run migrations in production
	docker compose -f docker-compose.prod.yml run --rm --no-deps web python manage.py migrate --no-input

prod-createsuperuser: ## Create a superuser in production
	docker compose -f docker-compose.prod.yml run --rm --no-deps web python manage.py createsuperuser

# =============================================================================
# Backup and recovery targets
# =============================================================================
backup: ## Run a full backup (database + config + evidence sync)
	@./scripts/backup.sh

restore: ## Restore database from backup: make restore BACKUP=/path/to/file
	@./scripts/restore.sh --backup $(BACKUP)

verify-backup: ## Verify a backup file without restoring to production: make verify-backup BACKUP=/path/to/file
	@./scripts/verify_backup.sh --backup $(BACKUP)

# =============================================================================
# Security scanning targets
# =============================================================================
security-check: ## Run full security scan (bandit + pip-audit + ruff + Django check)
	@./scripts/security_check.sh

security-check-strict: ## Run security scan and fail on any HIGH finding
	@./scripts/security_check.sh --fail-on-high

sast: ## Run Bandit SAST only
	bandit -r beevision/ -c .bandit

semgrep: ## Run Semgrep custom rules (requires semgrep installed)
	semgrep --config .semgrep.yml beevision/

pip-audit: ## Run pip-audit dependency vulnerability scan
	pip-audit -r requirements/production.txt --no-deps

django-check: ## Run Django security deployment check
	DJANGO_SETTINGS_MODULE=beevision.config.settings.production \
	python manage.py check --deploy
