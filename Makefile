# Homeward local workflow
# make up / seed / extract / test / deploy

SHELL := /bin/bash
.DEFAULT_GOAL := help

ifneq (,$(wildcard .env))
include .env
export
endif

COMPOSE ?= docker compose
PYTHON  ?= python3
MVN     ?= mvn
TARGET  ?= dev

.PHONY: help up down seed extract test test-python test-java lint deploy bundle-validate bundle-deploy clean

help:
	@echo "Homeward targets:"
	@echo "  make up               Start Oracle, SQL Server, Postgres, and Kafka"
	@echo "  make down             Stop local containers"
	@echo "  make seed             Generate and load synthetic legacy data"
	@echo "  make extract          Run the Java extractor into ./landing"
	@echo "  make test             Run pytest and mvn verify"
	@echo "  make lint             Run ruff on the Python package and tests"
	@echo "  make deploy           Validate and deploy the Databricks bundle to TARGET=$(TARGET)"
	@echo "  make clean            Remove local build and landing artifacts"

up:
	$(COMPOSE) up -d --wait oracle sqlserver postgres kafka

down:
	$(COMPOSE) down

seed:
	bash legacy/seed/load_all.sh

extract:
	mkdir -p landing
	$(COMPOSE) --profile extract up -d --build extractor
	@echo "Extractor listening on http://localhost:$${EXTRACTOR_PORT:-8080}"

test: test-python test-java

test-python:
	$(PYTHON) -m pytest tests/unit tests/reconciliation

test-java:
	cd extractor && $(MVN) -B verify

lint:
	$(PYTHON) -m ruff check src tests legacy notebooks

bundle-validate:
	databricks bundle validate -t $(TARGET)

bundle-deploy:
	databricks bundle deploy -t $(TARGET)

deploy: bundle-validate bundle-deploy

clean:
	rm -rf landing extractor/target dist build .pytest_cache .ruff_cache
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
