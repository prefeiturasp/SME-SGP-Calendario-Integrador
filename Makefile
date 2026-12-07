COMPOSE = docker compose -f docker-compose-dev.yml
RUN = $(COMPOSE) run --rm --no-deps web
RUN_COM_BANCO = $(COMPOSE) run --rm web

.PHONY: help run worker build stop test test-postgres lint coverage schema \
	docs migrate makemigrations

help:
	@echo Alvos disponiveis:
	@echo   make run             sobe web, worker, banco e RabbitMQ
	@echo   make worker          acompanha o log do worker
	@echo   make build           reconstroi a imagem de desenvolvimento
	@echo   make stop            para e remove os containers
	@echo   make test            roda os testes
	@echo   make test-postgres   roda os testes que precisam de PostgreSQL
	@echo   make lint            roda black, ruff e mypy
	@echo   make coverage        roda os testes com cobertura minima de 80
	@echo   make schema          valida e gera o schema OpenAPI em schema.yml
	@echo   make docs            gera a documentacao em docs/_build/html
	@echo   make migrate         aplica as migrations no banco legado
	@echo   make makemigrations  cria migrations a partir dos models

run:
	$(COMPOSE) up -d

worker:
	$(COMPOSE) logs -f worker

build:
	$(COMPOSE) build

stop:
	$(COMPOSE) down

test:
	$(RUN) pytest

test-postgres:
	$(COMPOSE) run --rm -e TESTES_COM_POSTGRES=1 web pytest -m postgres

lint:
	$(RUN) sh -c "black --check . && ruff check . && mypy"

coverage:
	$(RUN) pytest --cov --cov-report=term-missing --cov-report=xml

schema:
	$(RUN) python manage.py spectacular --validate --fail-on-warn \
		--file schema.yml

docs:
	$(RUN) sphinx-build -W -b html docs docs/_build/html

migrate:
	$(RUN_COM_BANCO) python manage.py migrate

makemigrations:
	$(RUN) python manage.py makemigrations
