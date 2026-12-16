"""Concorrência: duas réplicas com mensagens do mesmo registro.

Só roda no PostgreSQL (``make test-postgres``): o SQLite não tem
``SELECT ... FOR UPDATE``.
"""

import threading
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from django.conf import settings
from django.db import connection, connections

from apps.integrador.constants import Decisao
from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoSimulado,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.tests.dados import (
    PAYLOAD_TIPO_CALENDARIO,
    OutboxEmMemoria,
)

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        "postgresql" not in settings.DATABASES["default"]["ENGINE"],
        reason="Precisa de PostgreSQL: rode com make test-postgres.",
    ),
]

ESPERA_MAXIMA_SEGUNDOS = 10


class LegadoLento(RepositorioLegadoSimulado):
    """Legado que segura a próxima gravação até ser liberado."""

    def __init__(self) -> None:
        """Começa sem segurar gravações."""
        super().__init__()
        self.segurar = False
        self.gravando = threading.Event()
        self.liberar = threading.Event()

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Se ``segurar`` estiver ligado, avisa e espera a liberação."""
        if self.segurar:
            self.segurar = False
            self.gravando.set()
            assert self.liberar.wait(ESPERA_MAXIMA_SEGUNDOS)
        super().inserir_ou_atualizar(tabela, dados, referencias)


def _em_thread(
    funcao: Callable[[], Decisao], resultados: dict[str, Any], nome: str
) -> threading.Thread:
    """Roda a função em outra thread, com conexão própria ao banco."""

    def alvo() -> None:
        try:
            resultados[nome] = funcao()
        except Exception as erro:
            resultados[nome] = erro
        finally:
            connections.close_all()

    thread = threading.Thread(target=alvo)
    thread.start()
    return thread


def _esperar_bloqueio() -> None:
    """Espera alguma conexão ficar parada esperando um lock."""
    limite = time.monotonic() + ESPERA_MAXIMA_SEGUNDOS
    with connection.cursor() as cursor:
        while time.monotonic() < limite:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE wait_event_type = 'Lock' "
                "AND datname = current_database()"
            )
            if cursor.fetchone()[0]:
                return
            time.sleep(0.05)
    pytest.fail("A segunda mensagem não esperou pelo lock do registro.")


def _corpo(transaction_id: UUID) -> dict[str, str]:
    """Corpo da mensagem publicada pelo Microsserviço."""
    return {"transaction_id": str(transaction_id)}


def _registrar_alteracao(outbox: OutboxEmMemoria, sequencia: int) -> UUID:
    """Grava na outbox a alteração de número ``sequencia`` do registro."""
    return outbox.adicionar(
        sequencia=sequencia,
        payload={**PAYLOAD_TIPO_CALENDARIO, "nome": f"Versão {sequencia}"},
    )


def test_mesmo_registro_em_paralelo_aplica_em_ordem() -> None:
    """A sequência 3 espera a 2 terminar, em vez de ver uma lacuna.

    Com a sequência 1 já aplicada, a réplica A grava a 2 e fica parada
    no meio da transação. A réplica B recebe a 3 do mesmo registro e
    espera o lock do controle. Quando A faz commit, B lê a 2 já aplicada
    e grava a 3. Sem o lock, B leria a 1 e adiaria a 3.
    """
    outbox = OutboxEmMemoria()
    legado = LegadoLento()
    orquestrador = OrquestradorSincronizacao(
        repositorio_outbox=outbox, repositorio_legado=legado
    )
    orquestrador.processar(_corpo(_registrar_alteracao(outbox, 1)))
    segunda = _registrar_alteracao(outbox, 2)
    terceira = _registrar_alteracao(outbox, 3)
    resultados: dict[str, Any] = {}

    legado.segurar = True
    replica_a = _em_thread(
        lambda: orquestrador.processar(_corpo(segunda)), resultados, "a"
    )
    assert legado.gravando.wait(ESPERA_MAXIMA_SEGUNDOS)
    replica_b = _em_thread(
        lambda: orquestrador.processar(_corpo(terceira)), resultados, "b"
    )
    _esperar_bloqueio()
    legado.liberar.set()
    replica_a.join(ESPERA_MAXIMA_SEGUNDOS)
    replica_b.join(ESPERA_MAXIMA_SEGUNDOS)

    assert resultados == {"a": Decisao.APLICAR, "b": Decisao.APLICAR}
    assert [g["dados"]["nome"] for g in legado.gravacoes] == [
        "Versão 1",
        "Versão 2",
        "Versão 3",
    ]
    assert ControleSincronizacao.objects.get().ultima_sequencia == 3
