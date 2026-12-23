#!/bin/sh

set -e

echo "==> Validando migrations versionadas"
python manage.py makemigrations --check --dry-run

echo "==> Aplicando migrations"
python manage.py migrate --fake-initial

echo "==> Migrations concluidas"
