"""Pool e timeouts da conexão com o SGP_DB.

Só roda no PostgreSQL (``make test-postgres``).
"""

import psycopg
import pytest
from django.conf import settings
from django.db import (
    OperationalError,
    close_old_connections,
    connection,
    transaction,
)

from apps.integrador.services.retentativas import (
    Destino,
    GerenciadorRetentativas,
)

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        "postgresql" not in settings.DATABASES["default"]["ENGINE"],
        reason="Precisa de PostgreSQL: rode com make test-postgres.",
    ),
]


def _consultar(sql: str) -> object:
    """Devolve a primeira coluna da primeira linha."""
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchone()[0]


def test_timeout_de_consulta_vem_da_configuracao() -> None:
    """O PostgreSQL recebe o ``statement_timeout`` do ambiente."""
    milissegundos = _consultar(
        "SELECT setting::int FROM pg_settings "
        "WHERE name = 'statement_timeout'"
    )

    assert milissegundos == settings.DB_TIMEOUT_CONSULTA_SEGUNDOS * 1000


def test_timeout_de_consulta_vai_para_o_retry() -> None:
    """Consulta que estoura o tempo é falha transitória."""
    with pytest.raises(OperationalError) as info, transaction.atomic():
        _consultar("SELECT set_config('statement_timeout', '50ms', true)")
        _consultar("SELECT pg_sleep(5)")

    decisao = GerenciadorRetentativas(3).decidir(info.value, None)
    assert decisao.destino is Destino.RETRY


def test_conexao_derrubada_e_trocada_na_proxima_mensagem() -> None:
    """Depois de uma queda do banco, o pool entrega outra conexão."""
    pid = _consultar("SELECT pg_backend_pid()")
    banco = connection.settings_dict
    with psycopg.connect(
        dbname=banco["NAME"],
        user=banco["USER"],
        password=banco["PASSWORD"],
        host=banco["HOST"],
        port=banco["PORT"],
        autocommit=True,
    ) as outra:
        outra.execute("SELECT pg_terminate_backend(%s, 5000)", [pid])

    close_old_connections()

    assert _consultar("SELECT pg_backend_pid()") != pid
