"""Testes da topologia do RabbitMQ."""

from typing import Any

from apps.integrador.consumers.topologia import criar_topologia


def test_fila_principal_igual_a_do_microsservico() -> None:
    """Mesmo nome, binding e dead-letter que o Microsserviço declara."""
    topologia: Any = criar_topologia()

    assert topologia.exchange.name == "sme.sgp.calendario.integracao"
    assert topologia.exchange.type == "direct"
    assert topologia.exchange.durable
    assert topologia.fila.name == "sme.sgp.calendario.integrador.outbox"
    assert topologia.fila.routing_key == "calendario.outbox.disponivel"
    assert topologia.fila.durable
    assert topologia.fila.queue_arguments == {
        "x-dead-letter-exchange": "sme.sgp.calendario.erros",
        "x-dead-letter-routing-key": "calendario.outbox.erro",
    }


def test_dlq_igual_a_do_microsservico() -> None:
    """A DLQ recebe o dead-letter da fila principal."""
    topologia: Any = criar_topologia()

    assert topologia.exchange_erros.name == "sme.sgp.calendario.erros"
    assert topologia.fila_erros.name == (
        "sme.sgp.calendario.integrador.outbox.dlq"
    )
    assert topologia.fila_erros.routing_key == "calendario.outbox.erro"
    assert not topologia.fila_erros.queue_arguments


def test_retry_devolve_a_fila_principal() -> None:
    """A mensagem que expira no retry volta à fila principal."""
    topologia: Any = criar_topologia()

    assert topologia.fila_retry.name == (
        "sme.sgp.calendario.integrador.outbox.retry"
    )
    assert topologia.fila_retry.queue_arguments == {
        "x-dead-letter-exchange": "sme.sgp.calendario.integracao",
        "x-dead-letter-routing-key": "calendario.outbox.disponivel",
    }
