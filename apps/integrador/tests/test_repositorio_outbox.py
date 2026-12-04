"""Testes do repositório de leitura da outbox."""

import json
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from django.db import connections

from apps.integrador.persistence.repositorio_outbox import RepositorioOutbox

pytestmark = pytest.mark.django_db(databases=["calendario"])

TRANSACTION_ID = UUID("6f1c2a3e-8b4d-4c5e-9f60-718293a4b5c6")


@pytest.fixture
def outbox() -> Iterator[None]:
    """Cria no banco ``calendario`` de teste uma outbox com um registro."""
    with connections["calendario"].cursor() as cursor:
        cursor.execute(
            "CREATE TABLE outbox ("
            "transaction_id TEXT PRIMARY KEY, tabela TEXT, "
            "registro_id INTEGER, codigo_uuid TEXT, acao TEXT, "
            "sequencia INTEGER, versao_payload INTEGER, payload TEXT, "
            "criado_em TEXT)"
        )
        cursor.execute(
            "INSERT INTO outbox VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                str(TRANSACTION_ID),
                "tipo_calendario",
                10,
                str(uuid4()),
                "ALTERAR",
                2,
                1,
                json.dumps({"id": 10, "nome": "Calendário 2027"}),
                "2026-12-04T10:00:00-03:00",
            ],
        )
    yield
    with connections["calendario"].cursor() as cursor:
        cursor.execute("DROP TABLE outbox")


@pytest.mark.usefixtures("outbox")
def test_obter_registro_existente() -> None:
    """Devolve as colunas do registro com o payload como dicionário."""
    registro = RepositorioOutbox().obter_por_transaction_id(TRANSACTION_ID)

    assert registro is not None
    assert registro["tabela"] == "tipo_calendario"
    assert registro["sequencia"] == 2
    assert registro["payload"] == {"id": 10, "nome": "Calendário 2027"}


@pytest.mark.usefixtures("outbox")
def test_obter_registro_inexistente() -> None:
    """Devolve None quando o transaction_id não está na outbox."""
    assert RepositorioOutbox().obter_por_transaction_id(uuid4()) is None
