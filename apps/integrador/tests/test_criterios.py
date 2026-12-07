"""Mensagens sem duplicidade e na ordem certa.

Cada mensagem passa pelo consumidor, pelo orquestrador e pelo controle
de sequência no banco. O RabbitMQ é o transporte em memória do kombu,
a outbox fica em memória e o legado é o simulado.
"""

from typing import Any
from uuid import UUID

import pytest
from kombu import Producer

from apps.integrador.consumers.consumidor import ProcessadorMensagens
from apps.integrador.consumers.topologia import Topologia
from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoSimulado,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.services.retentativas import GerenciadorRetentativas
from apps.integrador.tests.dados import (
    PAYLOAD_TIPO_CALENDARIO,
    OutboxEmMemoria,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def outbox() -> OutboxEmMemoria:
    """Outbox em memória."""
    return OutboxEmMemoria()


@pytest.fixture
def legado() -> RepositorioLegadoSimulado:
    """Legado simulado."""
    return RepositorioLegadoSimulado()


@pytest.fixture
def processador(
    canal: Any,
    topologia: Topologia,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> ProcessadorMensagens:
    """Consumidor com o orquestrador real e no máximo 3 tentativas."""
    return ProcessadorMensagens(
        topologia,
        Producer(canal),
        orquestrador=OrquestradorSincronizacao(
            repositorio_outbox=outbox, repositorio_legado=legado
        ),
        gerenciador=GerenciadorRetentativas(max_tentativas=3),
    )


def _registrar_alteracao(
    outbox: OutboxEmMemoria, sequencia: int, registro_id: int = 10
) -> UUID:
    """Grava na outbox a alteração de número ``sequencia`` do registro."""
    return outbox.adicionar(
        registro_id=registro_id,
        sequencia=sequencia,
        payload={
            **PAYLOAD_TIPO_CALENDARIO,
            "id": registro_id,
            "nome": f"Versão {sequencia}",
        },
    )


def _publicar(canal: Any, topologia: Topologia, transaction_id: UUID) -> None:
    """Publica o transaction_id como o Microsserviço."""
    Producer(canal).publish(
        {"transaction_id": str(transaction_id)},
        exchange=topologia.exchange,
        routing_key=topologia.fila.routing_key,
        serializer="json",
    )


def _consumir_fila(
    canal: Any, topologia: Topologia, processador: ProcessadorMensagens
) -> None:
    """Processa todas as mensagens que estão na fila principal."""
    while mensagem := canal.basic_get(topologia.fila.name):
        processador.processar(mensagem.decode(), mensagem)


def _devolver_retry(canal: Any, topologia: Topologia) -> int:
    """Faz o papel do TTL: move o retry de volta para a fila principal.

    Returns:
        Quantas mensagens voltaram.
    """
    devolvidas = 0
    while mensagem := canal.basic_get(topologia.fila_retry.name):
        Producer(canal).publish(
            mensagem.decode(),
            exchange=topologia.exchange,
            routing_key=topologia.fila.routing_key,
            serializer="json",
            headers=mensagem.headers,
        )
        mensagem.ack()
        devolvidas += 1
    return devolvidas


def _ultima_sequencia(registro_id: int = 10) -> int:
    """Última sequência aplicada no registro."""
    return ControleSincronizacao.objects.get(
        id_registro=registro_id
    ).ultima_sequencia


def _nomes_gravados(legado: RepositorioLegadoSimulado) -> list[str]:
    """Nome de cada versão gravada no legado, na ordem da gravação."""
    return [gravacao["dados"]["nome"] for gravacao in legado.gravacoes]


@pytest.mark.parametrize("entregas", [2, 3])
def test_mensagem_repetida_grava_uma_vez(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
    entregas: int,
) -> None:
    """O mesmo transaction_id entregue várias vezes grava uma vez só."""
    transaction_id = _registrar_alteracao(outbox, sequencia=1)
    for _ in range(entregas):
        _publicar(canal, topologia, transaction_id)

    _consumir_fila(canal, topologia, processador)

    assert _nomes_gravados(legado) == ["Versão 1"]
    assert _ultima_sequencia() == 1
    assert canal.basic_get(topologia.fila_retry.name) is None


def test_mensagem_antiga_descartada(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """A sequência 1 que chega de novo depois da 2 não volta o estado."""
    primeira = _registrar_alteracao(outbox, sequencia=1)
    segunda = _registrar_alteracao(outbox, sequencia=2)
    for transaction_id in (primeira, segunda, primeira):
        _publicar(canal, topologia, transaction_id)

    _consumir_fila(canal, topologia, processador)

    assert _nomes_gravados(legado) == ["Versão 1", "Versão 2"]
    assert _ultima_sequencia() == 2


def test_fora_de_ordem_termina_no_estado_certo(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """A 2 antes da 1 espera no retry e é aplicada depois da 1."""
    primeira = _registrar_alteracao(outbox, sequencia=1)
    segunda = _registrar_alteracao(outbox, sequencia=2)
    _publicar(canal, topologia, segunda)
    _publicar(canal, topologia, primeira)

    _consumir_fila(canal, topologia, processador)

    assert _nomes_gravados(legado) == ["Versão 1"]
    assert _devolver_retry(canal, topologia) == 1

    _consumir_fila(canal, topologia, processador)

    assert _nomes_gravados(legado) == ["Versão 1", "Versão 2"]
    assert _ultima_sequencia() == 2


def test_lacuna_nao_bloqueia_outro_registro(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Registro com lacuna vai ao retry; o outro registro é aplicado."""
    _publicar(canal, topologia, _registrar_alteracao(outbox, 2, 10))
    _publicar(canal, topologia, _registrar_alteracao(outbox, 1, 20))

    _consumir_fila(canal, topologia, processador)

    assert [g["dados"]["id"] for g in legado.gravacoes] == [20]
    assert _ultima_sequencia(registro_id=20) == 1
    assert not ControleSincronizacao.objects.filter(id_registro=10).exists()
    assert _devolver_retry(canal, topologia) == 1


def test_lacuna_sem_fim_vai_para_a_dlq(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Sem a sequência que falta, a mensagem desiste depois do limite."""
    _publicar(canal, topologia, _registrar_alteracao(outbox, sequencia=2))
    voltas = 0

    _consumir_fila(canal, topologia, processador)
    while _devolver_retry(canal, topologia):
        voltas += 1
        _consumir_fila(canal, topologia, processador)

    assert voltas == 3
    assert not legado.gravacoes
