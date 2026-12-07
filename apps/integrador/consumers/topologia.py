"""Exchanges e filas do RabbitMQ usadas pelo integrador."""

from dataclasses import dataclass

from django.conf import settings
from kombu import Exchange, Queue


@dataclass(frozen=True)
class Topologia:
    """Exchanges e filas declaradas pelo integrador.

    Attributes:
        exchange: Exchange em que o Microsserviço publica.
        exchange_erros: Exchange de dead-letter da fila principal.
        fila: Fila principal, consumida pelo integrador.
        fila_erros: Fila de falhas (DLQ).
        fila_retry: Fila de espera antes de nova tentativa; ao expirar,
            a mensagem volta para a fila principal.
    """

    exchange: Exchange
    exchange_erros: Exchange
    fila: Queue
    fila_erros: Queue
    fila_retry: Queue


def criar_topologia() -> Topologia:
    """Monta a topologia a partir das variáveis de ambiente.

    Exchanges, fila principal e DLQ têm os mesmos argumentos que o
    Microsserviço usa ao declará-las; qualquer diferença faz o RabbitMQ
    recusar a declaração (``PRECONDITION_FAILED``).

    Returns:
        Exchanges e filas, ainda não declaradas no broker.
    """
    exchange = Exchange(
        settings.RABBITMQ_EXCHANGE, type="direct", durable=True
    )
    exchange_erros = Exchange(
        settings.RABBITMQ_DEAD_LETTER_EXCHANGE, type="direct", durable=True
    )
    fila = Queue(
        settings.RABBITMQ_QUEUE,
        exchange=exchange,
        routing_key=settings.RABBITMQ_ROUTING_KEY,
        durable=True,
        queue_arguments={
            "x-dead-letter-exchange": settings.RABBITMQ_DEAD_LETTER_EXCHANGE,
            "x-dead-letter-routing-key": (
                settings.RABBITMQ_DEAD_LETTER_ROUTING_KEY
            ),
        },
    )
    fila_erros = Queue(
        settings.RABBITMQ_DEAD_LETTER_QUEUE,
        exchange=exchange_erros,
        routing_key=settings.RABBITMQ_DEAD_LETTER_ROUTING_KEY,
        durable=True,
    )
    # Sem TTL na fila: a espera vai em cada mensagem (``expiration``), e
    # mudar ESPERA_RETENTATIVA_SEGUNDOS não exige recriar a fila.
    fila_retry = Queue(
        settings.RABBITMQ_RETRY_QUEUE,
        durable=True,
        queue_arguments={
            "x-dead-letter-exchange": settings.RABBITMQ_EXCHANGE,
            "x-dead-letter-routing-key": settings.RABBITMQ_ROUTING_KEY,
        },
    )
    return Topologia(exchange, exchange_erros, fila, fila_erros, fila_retry)
