"""Consumidor das mensagens do Calendário, hospedado no worker Celery."""

import logging
from typing import Any

from celery import bootsteps
from django.conf import settings
from django.db import close_old_connections
from kombu import Consumer, Producer
from kombu.common import maybe_declare  # type: ignore[import-not-found]
from kombu.message import Message
from kombu.transport.base import StdChannel
from sme_sidecar_sdk import correlation_context
from sme_sidecar_sdk.observability.tracing import get_tracer

from apps.integrador.consumers.topologia import Topologia, criar_topologia
from apps.integrador.domain.events import MensagemSincronizacao
from apps.integrador.domain.excecoes import MensagemInvalidaError
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.services.retentativas import (
    CABECALHO_TENTATIVAS,
    Destino,
    GerenciadorRetentativas,
)

logger = logging.getLogger(__name__)


def obter_id_correlacao(corpo: Any) -> str | None:
    """Lê do corpo o ``transaction_id``, usado como id de correlação.

    Args:
        corpo: Corpo JSON já decodificado.

    Returns:
        O ``transaction_id``, ou ``None`` se o corpo for inválido; nesse
        caso, o SDK gera um id só para agrupar os logs da mensagem.
    """
    try:
        return str(MensagemSincronizacao.de_corpo(corpo).transaction_id)
    except MensagemInvalidaError:
        return None


class ProcessadorMensagens:
    """Entrega a mensagem ao orquestrador e decide ack, retry ou falha.

    Args:
        topologia: Filas usadas no retry.
        produtor: Publica no retry, no mesmo canal do consumo.
        espera_segundos: Tempo na fila de retry antes de nova tentativa.
        orquestrador: Aplica a mensagem no legado.
        gerenciador: Decide entre retry e fila de falhas.
    """

    def __init__(
        self,
        topologia: Topologia,
        produtor: Producer,
        espera_segundos: int | None = None,
        orquestrador: OrquestradorSincronizacao | None = None,
        gerenciador: GerenciadorRetentativas | None = None,
    ) -> None:
        """Usa os serviços informados ou os padrões."""
        self.topologia = topologia
        self.produtor = produtor
        self.espera_segundos = (
            espera_segundos or settings.ESPERA_RETENTATIVA_SEGUNDOS
        )
        self.orquestrador = orquestrador or OrquestradorSincronizacao()
        self.gerenciador = gerenciador or GerenciadorRetentativas(
            settings.MAX_TENTATIVAS_SINCRONIZACAO
        )

    def processar(self, corpo: Any, mensagem: Message) -> None:
        """Processa uma mensagem da fila principal.

        O ack só acontece depois do commit no SGP_DB. Em falha
        transitória, a mensagem é copiada para a fila de retry e a
        original recebe ack; em falha permanente ou tentativas esgotadas,
        recebe ``reject`` e o RabbitMQ a leva para a DLQ.

        Todos os logs do processamento saem com o ``transaction_id`` como
        id de correlação.

        Args:
            corpo: Corpo JSON já decodificado.
            mensagem: Mensagem AMQP recebida.
        """
        with (
            correlation_context(correlation_id=obter_id_correlacao(corpo)),
            get_tracer(__name__).start_as_current_span("processar_mensagem"),
        ):
            close_old_connections()
            try:
                self.orquestrador.processar(corpo)
            except Exception as erro:
                self._tratar_falha(corpo, mensagem, erro)
            else:
                mensagem.ack()
            finally:
                close_old_connections()

    def rejeitar_invalida(self, mensagem: Message, erro: Exception) -> None:
        """Manda para a DLQ a mensagem que nem pôde ser decodificada.

        Args:
            mensagem: Mensagem AMQP recebida.
            erro: Erro da decodificação.
        """
        logger.error("Mensagem não decodificada, enviada à DLQ: %r", erro)
        mensagem.reject(requeue=False)

    def _tratar_falha(
        self, corpo: Any, mensagem: Message, erro: Exception
    ) -> None:
        """Envia a mensagem para o retry ou para a DLQ.

        Args:
            corpo: Corpo JSON já decodificado.
            mensagem: Mensagem AMQP recebida.
            erro: Erro do processamento.
        """
        decisao = self.gerenciador.decidir(erro, mensagem.headers)
        if decisao.destino is Destino.FALHAS:
            logger.error(
                "Mensagem enviada à DLQ após %s tentativa(s): %r",
                decisao.tentativas,
                erro,
            )
            mensagem.reject(requeue=False)
            return

        logger.warning(
            "Mensagem enviada ao retry (tentativa %s): %r",
            decisao.tentativas,
            erro,
        )

        self.produtor.publish(
            corpo,
            exchange="",
            routing_key=self.topologia.fila_retry.name,
            serializer="json",
            headers={CABECALHO_TENTATIVAS: decisao.tentativas},
            expiration=self.espera_segundos,
        )
        mensagem.ack()


class ConsumidorEventosCalendario(bootsteps.ConsumerStep):
    """Bootstep do worker que consome a fila principal do integrador."""

    def get_consumers(self, channel: StdChannel) -> list[Consumer]:
        """Declara a topologia e cria o consumidor da fila principal.

        Args:
            channel: Canal AMQP aberto pelo worker.

        Returns:
            Consumidor da fila principal, uma mensagem por vez.
        """
        topologia = criar_topologia()
        maybe_declare(topologia.fila_erros, channel)
        maybe_declare(topologia.fila_retry, channel)
        processador = ProcessadorMensagens(topologia, Producer(channel))
        return [
            Consumer(
                channel,
                queues=[topologia.fila],
                callbacks=[processador.processar],
                on_decode_error=processador.rejeitar_invalida,
                accept=["json"],
                prefetch_count=1,
            )
        ]
