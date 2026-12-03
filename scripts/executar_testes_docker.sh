#!/usr/bin/env bash
# Roda os testes com cobertura dentro do container de desenvolvimento.
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose -f docker-compose-dev.yml build web
docker compose -f docker-compose-dev.yml run --rm --no-deps web \
    pytest --cov --cov-report=term-missing --cov-report=xml
