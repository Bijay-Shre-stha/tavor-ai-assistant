# Shortcuts only: every target is a plain command you can run without make.
# Recipes avoid shell-specific syntax so they work under Windows cmd and Unix sh.

-include .env
export
OLLAMA_MODEL ?= qwen3:4b

.PHONY: help install model index calibrate run test check up down logs

help:
	@echo make install  - CPU-only torch + requirements.txt
	@echo make model    - ollama pull $(OLLAMA_MODEL)
	@echo make index    - build storage/ from documents/
	@echo make calibrate - top retrieval scores, suggested SIMILARITY_THRESHOLD
	@echo make run      - start the API on :8000, auto-reload
	@echo make test     - pytest
	@echo make check    - rag-check against the running API
	@echo make up       - docker compose: ollama + model pull + api
	@echo make down     - stop the docker stack
	@echo make logs     - follow docker logs

install:
	python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
	python -m pip install -r requirements.txt pytest

model:
	ollama pull $(OLLAMA_MODEL)

index:
	python scripts/build_index.py

calibrate:
	python scripts/calibrate_threshold.py

run:
	python -m uvicorn app.main:app --reload

test:
	python -m pytest -q

check:
	python .claude/skills/rag-check/check.py

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f
