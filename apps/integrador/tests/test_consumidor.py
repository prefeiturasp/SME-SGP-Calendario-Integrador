"""Testes do consumidor, com o transporte em memória do kombu."""

import io
import json
import logging
from typing import Any

import pytest
from django.db import OperationalError
from kombu import Producer
from sme_sidecar_sdk import Settings, get_correlation_id
from sme_sidecar_sdk.observability.logging import configure_logging

from apps.integrador.constants import Decisao
from apps.integrador.consumers.consumidor import (
    ConsumidorEventosCalendario,
    ProcessadorMensagens,
)
from apps.integrador.consumers.topologia import Topologia
from apps.integrador.domain.excecoes import (
    LacunaSequenciaError,
    MensagemInvalidaError,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.services.retentativas import GerenciadorRetentativas
from config import celery_app


class OrquestradorFalso(OrquestradorSincronizacao):
    """Orquestrador que falha conforme o corpo da mensagem."""

    ERROS: dict[str, Exception] = {
        "lacuna": LacunaSequenciaError("lacuna"),
        "invalida": MensagemInvalidaError("invalida"),
        "banco": OperationalError("SGP_DB indisponível"),
    }

    def __init__(self) -> None:
        """Começa sem mensagens processadas."""
        self.processadas: list[Any] = []
        self.correlacoes: list[str | None] = []

    def processar(self, corpo: object) -> Decisao:
        """Registra o corpo e falha se ele pedir."""
        self.processadas.append(corpo)
        self.correlacoes.append(get_correlation_id())
        assert isinstance(corpo, dict)
        erro = self.ERROS.get(corpo.get("falha", ""))
        if erro:
            raise erro
        return Decisao.APLICAR


@pytest.fixture
def orquestrador() -> OrquestradorFalso:
    """Orquestrador falso."""
    return OrquestradorFalso()


@pytest.fixture
def processador(
    canal: Any, topologia: Topologia, orquestrador: OrquestradorFalso
) -> ProcessadorMensagens:
    """Processador com 15 s de espera e no máximo 3 tentativas."""
    return ProcessadorMensagens(
        topologia,
        Producer(canal),
        espera_segundos=15,
        orquestrador=orquestrador,
        gerenciador=GerenciadorRetentativas(max_tentativas=3),
    )


def _publicar(
    canal: Any,
    topologia: Topologia,
    corpo: dict[str, Any],
    headers: dict[str, Any] | None = None,
) -> None:
    """Publica como o Microsserviço: exchange e routing key principais."""
    Producer(canal).publish(
        corpo,
        exchange=topologia.exchange,
        routing_key=topologia.fila.routing_key,
        serializer="json",
        headers=headers or {},
    )


def _processar_proxima(
    canal: Any, topologia: Topologia, processador: ProcessadorMensagens
) -> Any:
    """Tira a próxima mensagem da fila principal e a processa."""
    mensagem = canal.basic_get(topologia.fila.name)
    processador.processar(mensagem.decode(), mensagem)
    return mensagem


def test_sucesso_da_ack(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Mensagem aplicada recebe ack e não vai para outra fila."""
    _publicar(canal, topologia, {"transaction_id": "1"})

    mensagem = _processar_proxima(canal, topologia, processador)

    assert mensagem.acknowledged
    assert mensagem._state == "ACK"
    assert canal.basic_get(topologia.fila_retry.name) is None


def test_falha_transitoria_vai_para_retry(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Copia para o retry com tentativa e espera e dá ack."""
    _publicar(canal, topologia, {"falha": "lacuna"})

    original = _processar_proxima(canal, topologia, processador)
    retry = canal.basic_get(topologia.fila_retry.name)

    assert original._state == "ACK"
    assert retry.decode() == {"falha": "lacuna"}
    assert retry.headers["x-tentativas"] == 1
    assert retry.properties["delivery_mode"] == 2
    assert retry.properties["expiration"] == "15000"


def test_retry_incrementa_tentativas(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Mensagem que volta do retry e falha de novo soma uma tentativa."""
    _publicar(canal, topologia, {"falha": "lacuna"}, {"x-tentativas": 2})

    _processar_proxima(canal, topologia, processador)

    assert canal.basic_get(topologia.fila_retry.name).headers == {
        "x-tentativas": 3
    }


def test_tentativas_esgotadas_rejeita(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Depois do limite, rejeita sem requeue: o broker leva à DLQ."""
    _publicar(canal, topologia, {"falha": "lacuna"}, {"x-tentativas": 3})

    mensagem = _processar_proxima(canal, topologia, processador)

    assert mensagem._state == "REJECTED"
    assert canal.basic_get(topologia.fila_retry.name) is None


def test_falha_permanente_rejeita(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Mensagem fora do contrato vai direto para a DLQ."""
    _publicar(canal, topologia, {"falha": "invalida"})

    mensagem = _processar_proxima(canal, topologia, processador)

    assert mensagem._state == "REJECTED"
    assert canal.basic_get(topologia.fila_retry.name) is None


def test_consumo_continua_depois_de_falha_do_banco(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    orquestrador: OrquestradorFalso,
    fechamentos: list[None],
) -> None:
    """Queda do banco manda a mensagem ao retry e a próxima segue."""
    _publicar(canal, topologia, {"falha": "banco"})
    _publicar(canal, topologia, {"transaction_id": "2"})

    primeira = _processar_proxima(canal, topologia, processador)
    segunda = _processar_proxima(canal, topologia, processador)

    assert primeira._state == "ACK"
    assert canal.basic_get(topologia.fila_retry.name) is not None
    assert segunda._state == "ACK"
    assert orquestrador.processadas[1] == {"transaction_id": "2"}
    assert len(fechamentos) == 4


def test_rejeitar_invalida(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
) -> None:
    """Mensagem que não decodifica vai para a DLQ."""
    _publicar(canal, topologia, {"transaction_id": "1"})
    mensagem = canal.basic_get(topologia.fila.name)

    processador.rejeitar_invalida(mensagem, ValueError("não é JSON"))

    assert mensagem._state == "REJECTED"


def test_step_consome_a_fila_principal(
    canal: Any, topologia: Topologia
) -> None:
    """O bootstep cria um consumidor da fila principal, um por vez."""
    passo = ConsumidorEventosCalendario(parent=None)

    consumidores: list[Any] = passo.get_consumers(canal)
    consumidor_kombu = consumidores[0]

    assert [fila.name for fila in consumidor_kombu.queues] == [
        topologia.fila.name
    ]
    assert consumidor_kombu.accept == {"application/json"}
    assert consumidor_kombu.prefetch_count == 1


def test_step_entrega_mensagem_ao_processador(
    canal: Any,
    topologia: Topologia,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mensagem publicada chega ao processador e recebe ack."""
    recebidas: list[Any] = []
    monkeypatch.setattr(
        OrquestradorSincronizacao,
        "processar",
        lambda _self, corpo: recebidas.append(corpo),
    )
    consumidores: list[Any] = ConsumidorEventosCalendario(
        parent=None
    ).get_consumers(canal)
    _publicar(canal, topologia, {"transaction_id": "1"})

    with consumidores[0]:
        canal.connection.client.drain_events(timeout=1)

    assert recebidas == [{"transaction_id": "1"}]


def test_step_registrado_no_worker() -> None:
    """O worker Celery sobe com o consumidor do Calendário."""
    assert (
        "apps.integrador.consumers.consumidor:ConsumidorEventosCalendario"
        in celery_app.steps["consumer"]
    )


TRANSACTION_ID = "7c2f0d5e-3a41-4a0e-9d54-0f4b6a1c2d3e"


def test_transaction_id_e_o_id_de_correlacao(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    orquestrador: OrquestradorFalso,
) -> None:
    """A correlação vale durante o processamento e termina com ele."""
    _publicar(canal, topologia, {"transaction_id": TRANSACTION_ID})

    _processar_proxima(canal, topologia, processador)

    assert orquestrador.correlacoes == [TRANSACTION_ID]
    assert get_correlation_id() is None


def test_corpo_invalido_recebe_correlacao_gerada(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    orquestrador: OrquestradorFalso,
) -> None:
    """Sem ``transaction_id`` válido, o SDK gera o id da mensagem."""
    _publicar(canal, topologia, {"transaction_id": "1"})

    _processar_proxima(canal, topologia, processador)

    assert orquestrador.correlacoes[0] not in (None, "1")


def test_log_de_falha_traz_o_transaction_id(
    canal: Any,
    topologia: Topologia,
    processador: ProcessadorMensagens,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O log em JSON do retry sai com o id da mensagem."""
    saida = io.StringIO()
    raiz = logging.getLogger()
    monkeypatch.setattr(raiz, "handlers", list(raiz.handlers))
    monkeypatch.setattr("sys.stdout", saida)
    nivel = raiz.level
    configure_logging(
        Settings(log_level="INFO", log_format="json", log_queue="")
    )
    _publicar(
        canal,
        topologia,
        {"transaction_id": TRANSACTION_ID, "falha": "banco"},
    )

    try:
        _processar_proxima(canal, topologia, processador)
    finally:
        raiz.setLevel(nivel)

    linha = json.loads(saida.getvalue().splitlines()[-1])
    assert linha["request_id"] == TRANSACTION_ID
    assert "retry" in linha["event"]
