.PHONY: help install install-dev install-hooks test test-unit test-integration lint format check clean

PRE_COMMIT := $(shell if [ -x .venv/bin/pre-commit ]; then echo .venv/bin/pre-commit; else echo pre-commit; fi)
PYTHON := $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3.12; fi)

help:
	@echo "Available targets:"
	@echo "  install          - Install the package"
	@echo "  install-dev      - Install dev extras and git pre-commit hooks"
	@echo "  install-hooks    - Install pre-commit hooks"
	@echo "  test-unit        - Unit tests with coverage (no cloud)"
	@echo "  test-integration - Mocked integration tests"
	@echo "  lint             - pre-commit run --all-files"
	@echo "  format           - black and isort"
	@echo "  check            - Same gate as CI"
	@echo "  clean            - Remove caches and build artifacts"

install:
	$(PYTHON) -m pip install --upgrade pip "setuptools<71" wheel
	$(PYTHON) -m pip install --no-build-isolation -e .

install-dev:
	$(PYTHON) -m pip install --upgrade pip "setuptools<71" wheel
	$(PYTHON) -m pip install --no-build-isolation -e ".[dev]"
	@$(MAKE) install-hooks

install-hooks:
	@command -v $(PRE_COMMIT) >/dev/null 2>&1 || { echo "pre-commit not found. Run: make install-dev"; exit 1; }
	$(PRE_COMMIT) install --install-hooks

test:
	$(PYTHON) -m pytest tests/ -v --tb=short

test-unit:
	$(PYTHON) -m pytest tests/unit/ -v --tb=short --cov=library --cov=helpers --cov=framework --cov=workflows --cov=cli --cov-report=term-missing

test-integration:
	$(PYTHON) -m pytest tests/integration/ -v --tb=short

lint:
	PATH="$(CURDIR)/.venv/bin:$$PATH" $(PRE_COMMIT) run --all-files --show-diff-on-failure

format:
	$(PYTHON) -m black --line-length=100 .
	$(PYTHON) -m isort --profile black --line-length 100 .

check: lint
	@echo "All pre-commit checks passed"

clean:
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
