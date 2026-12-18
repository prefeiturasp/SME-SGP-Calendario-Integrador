#!/bin/sh
# Prepara o PostgreSQL de desenvolvimento: schema do integrador no banco
# legado e banco do Calendário com o schema das tabelas do Calendário.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
CREATE SCHEMA IF NOT EXISTS "$SGP_DB_SCHEMA_CONTROLE_SINCRONIZACAO";
CREATE DATABASE "$POSTGRES_DB_CALENDARIO";
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB_CALENDARIO" <<EOSQL
CREATE SCHEMA IF NOT EXISTS "$CALENDARIO_DB_SCHEMA";
EOSQL
