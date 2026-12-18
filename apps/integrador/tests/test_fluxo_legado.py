"""Fluxo completo: RabbitMQ, outbox no SGP_CALENDARIO_DB e SGP_DB.

Só roda com PostgreSQL e RabbitMQ (``make test-postgres``).
"""

import json
import time
from collections.abc import Callable, Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from django.conf import settings
from django.db import connections
from django.test import override_settings
from kombu import Connection, Producer
from psycopg import sql

from apps.integrador.consumers.consumidor import ConsumidorEventosCalendario
from apps.integrador.consumers.topologia import Topologia, criar_topologia

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.django_db(
        transaction=True,
        databases=["default", settings.ALIAS_BANCO_CALENDARIO],
    ),
    pytest.mark.skipif(
        "postgresql" not in settings.DATABASES["default"]["ENGINE"],
        reason="Precisa de PostgreSQL: rode com make test-postgres.",
    ),
]

LIMITE_ESPERA_SEGUNDOS = 20
ID_CALENDARIO_LEGADO = 700
UUID_CALENDARIO = uuid4()
UUID_EVENTO = uuid4()

CONFIGURACAO = {
    "MODO_GRAVACAO_LEGADO": "real",
    "ESPERA_RETENTATIVA_SEGUNDOS": 1,
    "RABBITMQ_EXCHANGE": "teste.eventos",
    "RABBITMQ_QUEUE": "teste.outbox",
    "RABBITMQ_DEAD_LETTER_EXCHANGE": "teste.erros",
    "RABBITMQ_DEAD_LETTER_QUEUE": "teste.outbox.dlq",
    "RABBITMQ_RETRY_QUEUE": "teste.outbox.retry",
}

CRIAR_OUTBOX = """
CREATE TABLE outbox (
    transaction_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tabela varchar(100) NOT NULL,
    registro_id bigint NOT NULL,
    codigo_uuid uuid NOT NULL,
    acao varchar(10) NOT NULL,
    sequencia bigint NOT NULL,
    versao_payload smallint NOT NULL DEFAULT 1,
    payload jsonb NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now()
)
"""

CRIAR_LEGADO = """
CREATE TABLE public.tipo_calendario (
    id int8 GENERATED ALWAYS AS IDENTITY
        (START WITH 700) PRIMARY KEY,
    nome varchar(50) NOT NULL,
    modalidade int NOT NULL,
    excluido boolean NOT NULL DEFAULT false,
    codigo_uuid uuid NOT NULL UNIQUE
);
CREATE TABLE public.evento (
    id int8 GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome varchar(200) NOT NULL,
    tipo_calendario_id int8 NOT NULL REFERENCES public.tipo_calendario (id),
    codigo_uuid uuid NOT NULL UNIQUE
)
"""


class Fluxo:
    """Faz o papel do Microsserviço e hospeda o consumidor do worker."""

    def __init__(self, conexao: Any, topologia: Topologia) -> None:
        """Abre o canal e inicia o consumo como o worker."""
        self.conexao = conexao
        self.topologia = topologia
        self.canal = conexao.channel()
        consumidores: list[Any] = ConsumidorEventosCalendario(
            None
        ).get_consumers(self.canal)
        for consumidor in consumidores:
            consumidor.consume()

    def publicar(
        self,
        tabela: str,
        acao: str,
        sequencia: int,
        codigo_uuid: UUID,
        payload: dict[str, Any],
    ) -> UUID:
        """Grava na outbox e publica só o ``transaction_id``."""
        transaction_id = uuid4()
        with connections[settings.ALIAS_BANCO_CALENDARIO].cursor() as cursor:
            cursor.execute(
                "INSERT INTO outbox (transaction_id, tabela, registro_id, "
                "codigo_uuid, acao, sequencia, payload) "
                "VALUES (%s, %s, 10, %s, %s, %s, %s)",
                [
                    transaction_id,
                    tabela,
                    codigo_uuid,
                    acao,
                    sequencia,
                    json.dumps({"id": 10, **payload}),
                ],
            )
        Producer(self.canal).publish(
            {"transaction_id": str(transaction_id)},
            exchange=self.topologia.exchange,
            routing_key=self.topologia.fila.routing_key,
            serializer="json",
        )
        return transaction_id

    def consumir_ate(self, condicao: Callable[[], bool]) -> None:
        """Consome mensagens até a condição ser atendida."""
        limite = time.monotonic() + LIMITE_ESPERA_SEGUNDOS
        while not condicao():
            assert time.monotonic() < limite, "Tempo esgotado."
            try:
                self.conexao.drain_events(timeout=0.5)
            except TimeoutError:
                continue


def _montar_criacao_schema(schema: str) -> sql.Composed:
    """Monta a criação do schema da outbox."""
    return sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(
        sql.Identifier(schema)
    )


@pytest.fixture
def bancos() -> Iterator[None]:
    """Cria a outbox e as tabelas do legado."""
    calendario = connections[settings.ALIAS_BANCO_CALENDARIO]
    legado = connections["default"]
    with calendario.cursor() as cursor:
        cursor.execute(_montar_criacao_schema(settings.SCHEMA_CALENDARIO))
        cursor.execute(CRIAR_OUTBOX)
    with legado.cursor() as cursor:
        cursor.execute(CRIAR_LEGADO)
    yield
    with legado.cursor() as cursor:
        cursor.execute("DROP TABLE public.evento, public.tipo_calendario")
    with calendario.cursor() as cursor:
        cursor.execute("DROP TABLE outbox")


@pytest.fixture
def fluxo(bancos: None) -> Iterator[Fluxo]:
    """Filas próprias do teste e consumidor em modo real."""
    with (
        override_settings(**CONFIGURACAO),
        Connection(settings.CELERY_BROKER_URL) as conexao,
    ):
        topologia = criar_topologia()
        fluxo = Fluxo(conexao, topologia)
        yield fluxo
        fluxo.canal.close()
        canal: Any = conexao.channel()
        for fila in (
            topologia.fila,
            topologia.fila_erros,
            topologia.fila_retry,
        ):
            canal.queue_delete(fila.name)
        canal.exchange_delete(settings.RABBITMQ_EXCHANGE)
        canal.exchange_delete(settings.RABBITMQ_DEAD_LETTER_EXCHANGE)


def _consultar(consulta: str) -> list[tuple[Any, ...]]:
    """Lê do SGP_DB."""
    with connections["default"].cursor() as cursor:
        cursor.execute(consulta)
        return list(cursor.fetchall())


def _calendario(nome: str, excluido: bool = False) -> dict[str, Any]:
    """Payload de um tipo de calendário."""
    return {"nome": nome, "modalidade_id": 2, "excluido": excluido}


def test_inclui_altera_e_exclui(fluxo: Fluxo) -> None:
    """As três ações caem na mesma linha, com o id do legado."""
    consulta = (
        "SELECT id, nome, modalidade, excluido, codigo_uuid "
        "FROM public.tipo_calendario"
    )
    tabela, id_legado = "tipo_calendario", ID_CALENDARIO_LEGADO

    fluxo.publicar(tabela, "INSERIR", 1, UUID_CALENDARIO, _calendario("A"))
    fluxo.consumir_ate(
        lambda: (
            _consultar(consulta)
            == [(id_legado, "A", 2, False, UUID_CALENDARIO)]
        )
    )

    fluxo.publicar(tabela, "ALTERAR", 2, UUID_CALENDARIO, _calendario("B"))
    fluxo.publicar(
        tabela, "EXCLUIR", 3, UUID_CALENDARIO, _calendario("B", True)
    )
    fluxo.consumir_ate(
        lambda: (
            _consultar(consulta)
            == [(id_legado, "B", 2, True, UUID_CALENDARIO)]
        )
    )


def test_evento_espera_o_calendario(fluxo: Fluxo) -> None:
    """O evento que chega antes volta do retry e aponta para o legado."""
    fluxo.publicar(
        "evento",
        "INSERIR",
        1,
        UUID_EVENTO,
        {
            "nome": "Natal",
            "tipo_calendario_id": 10,
            "tipo_calendario_codigo_uuid": str(UUID_CALENDARIO),
        },
    )
    fluxo.publicar(
        "tipo_calendario", "INSERIR", 1, UUID_CALENDARIO, _calendario("A")
    )

    consulta = "SELECT tipo_calendario_id FROM public.evento"
    fluxo.consumir_ate(lambda: bool(_consultar(consulta)))

    assert _consultar(consulta) == [(ID_CALENDARIO_LEGADO,)]


def test_tabela_inexistente_vai_para_a_dlq(fluxo: Fluxo) -> None:
    """A mensagem fica na fila de falhas e nada é gravado."""
    transaction_id = fluxo.publicar(
        "tabela_nova", "INSERIR", 1, uuid4(), {"nome": "a"}
    )
    recebidas: list[Any] = []

    def chegou_na_dlq() -> bool:
        """Busca a mensagem na fila de falhas."""
        mensagem = fluxo.canal.basic_get(
            fluxo.topologia.fila_erros.name, no_ack=True
        )
        if mensagem:
            recebidas.append(json.loads(mensagem.body))
        return bool(recebidas)

    fluxo.consumir_ate(chegou_na_dlq)

    assert recebidas == [{"transaction_id": str(transaction_id)}]
    assert _consultar("SELECT 1 FROM controle_sincronizacao") == []
