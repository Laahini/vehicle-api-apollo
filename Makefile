PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: install test lint run clean

# Create a virtualenv and install everything
install:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -r requirements-dev.txt

# Unit + component tests
test:
	$(BIN)/pytest

# Style, import order and static types
lint:
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/mypy app

# Dev server with auto reload on http://localhost:8000
run:
	$(BIN)/uvicorn app.main:app --reload

clean:
	rm -rf $(VENV) .pytest_cache .mypy_cache .ruff_cache vehicles.db
