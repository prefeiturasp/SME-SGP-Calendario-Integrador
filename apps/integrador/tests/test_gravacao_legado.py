"""Gravação real numa tabela do legado.

Só roda no PostgreSQL (``make test-postgres``).
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from django.conf import settings
from django.db import (
    IntegrityError,
    OperationalError,
    close_old_connections,
    connection,
    transaction,
)

from apps.integrador.constants import Decisao
from apps.integrador.domain.excecoes import RegistroLegadoNaoEncontradoError
from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoReal,
)
from apps.integrador.persistence.repository import (
    RepositorioControleSincronizacao,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.tests.dados import (
    CODIGO_UUID,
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

ID_LEGADO = 500

CRIAR_TABELA = f"""
CREATE TABLE public.tipo_calendario (
    id int8 NOT NULL GENERATED ALWAYS AS IDENTITY (START WITH {ID_LEGADO}),
    ano_letivo int4 NOT NULL,
    nome varchar(50) NOT NULL,
    periodo int NOT NULL,
    modalidade int NOT NULL,
    situacao boolean NOT NULL DEFAULT true,
    criado_em timestamp NOT NULL,
    criado_por varchar(200) NOT NULL,
    alterado_em timestamp NULL,
    alterado_por varchar(200) NULL,
    criado_rf varchar(200) NOT NULL,
    alterado_rf varchar(200) NULL,
    excluido boolean NOT NULL DEFAULT false,
    migrado boolean NOT NULL DEFAULT false,
    semestre int4 NULL,
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
)
"""


class ControleComFalha(RepositorioControleSincronizacao):
    """Controle que falha depois da gravação no legado."""

    def registrar(
        self,
        tabela: str,
        id_registro: int,
        sequencia: int,
        transaction_id: UUID,
    ) -> None:
        """Simula uma falha entre as duas gravações."""
        raise OperationalError("falha ao registrar a sequência")


class LegadoQueCai(RepositorioLegadoReal):
    """Legado cuja conexão cai logo depois da gravação."""

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Grava e derruba a própria conexão antes do commit."""
        super().inserir_ou_atualizar(tabela, dados, referencias)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_terminate_backend(pg_backend_pid())")


@pytest.fixture(autouse=True)
def tabela_legado() -> Iterator[None]:
    """Cria ``tipo_calendario`` como no SGP_DB, com ids próprios."""
    with connection.cursor() as cursor:
        cursor.execute(CRIAR_TABELA)
    yield
    close_old_connections()
    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE public.tipo_calendario")


@pytest.fixture
def outbox() -> OutboxEmMemoria:
    """Outbox em memória."""
    return OutboxEmMemoria()


@pytest.fixture
def orquestrador(outbox: OutboxEmMemoria) -> OrquestradorSincronizacao:
    """Orquestrador com gravação real."""
    return OrquestradorSincronizacao(
        repositorio_outbox=outbox, repositorio_legado=RepositorioLegadoReal()
    )


def _corpo(transaction_id: UUID) -> dict[str, str]:
    """Corpo da mensagem publicada pelo Microsserviço."""
    return {"transaction_id": str(transaction_id)}


def _linhas() -> list[dict[str, Any]]:
    """Linhas da tabela do legado."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM public.tipo_calendario ORDER BY id")
        colunas = [coluna[0] for coluna in cursor.description]
        return [
            dict(zip(colunas, linha, strict=True))
            for linha in cursor.fetchall()
        ]


def test_inclusao_usa_o_id_do_legado(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Grava com o mesmo codigo_uuid, id próprio e horário local."""
    orquestrador.processar(_corpo(outbox.adicionar(acao="INSERIR")))

    (linha,) = _linhas()
    assert linha["id"] == ID_LEGADO
    assert linha["codigo_uuid"] == CODIGO_UUID
    assert linha["nome"] == "Calendário 2027"
    assert linha["modalidade"] == 1
    assert linha["criado_em"] == datetime(2026, 12, 4, 10)


def test_alteracao_atualiza_a_mesma_linha(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """A segunda sequência não cria outra linha."""
    orquestrador.processar(_corpo(outbox.adicionar(acao="INSERIR")))
    payload = {**PAYLOAD_TIPO_CALENDARIO, "nome": "Novo nome"}

    orquestrador.processar(
        _corpo(outbox.adicionar(sequencia=2, payload=payload))
    )

    (linha,) = _linhas()
    assert linha["id"] == ID_LEGADO
    assert linha["nome"] == "Novo nome"


def test_registro_da_carga_mantem_o_id(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Linha que já existia é achada pelo codigo_uuid; as outras ficam."""
    with connection.cursor() as cursor:
        for codigo_uuid in (uuid4(), CODIGO_UUID):
            cursor.execute(
                "INSERT INTO public.tipo_calendario (ano_letivo, nome, "
                "periodo, modalidade, criado_em, criado_por, criado_rf, "
                "codigo_uuid) VALUES (2020, 'Antigo', 1, 1, now(), 'a', "
                "'0', %s)",
                [codigo_uuid],
            )

    orquestrador.processar(_corpo(outbox.adicionar()))

    assert [(linha["id"], linha["nome"]) for linha in _linhas()] == [
        (ID_LEGADO, "Antigo"),
        (ID_LEGADO + 1, "Calendário 2027"),
    ]


def test_exclusao_logica(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Marca como excluída, com a autoria, e mantém a linha."""
    orquestrador.processar(_corpo(outbox.adicionar(acao="INSERIR")))
    payload = {
        **PAYLOAD_TIPO_CALENDARIO,
        "excluido": True,
        "alterado_por": "Maria",
    }

    orquestrador.processar(
        _corpo(outbox.adicionar(acao="EXCLUIR", sequencia=2, payload=payload))
    )

    (linha,) = _linhas()
    assert linha["excluido"] is True
    assert linha["alterado_por"] == "Maria"


def test_exclusao_de_registro_ausente(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Sem a linha no legado, a sequência não é registrada."""
    with pytest.raises(RegistroLegadoNaoEncontradoError):
        orquestrador.processar(_corpo(outbox.adicionar(acao="EXCLUIR")))

    assert not ControleSincronizacao.objects.exists()


def test_falha_no_controle_desfaz_a_gravacao(outbox: OutboxEmMemoria) -> None:
    """Linha e sequência são gravadas juntas ou não são gravadas."""
    orquestrador = OrquestradorSincronizacao(
        repositorio_outbox=outbox,
        repositorio_controle=ControleComFalha(),
        repositorio_legado=RepositorioLegadoReal(),
    )

    with pytest.raises(OperationalError):
        orquestrador.processar(_corpo(outbox.adicionar()))

    assert _linhas() == []
    assert not ControleSincronizacao.objects.exists()


def test_falha_na_gravacao_nao_registra_a_sequencia(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Linha recusada pelo legado não avança o controle."""
    payload = {**PAYLOAD_TIPO_CALENDARIO, "nome": None}

    with pytest.raises(IntegrityError):
        orquestrador.processar(_corpo(outbox.adicionar(payload=payload)))

    assert not ControleSincronizacao.objects.exists()


def test_timeout_nao_grava_e_a_nova_tentativa_aplica(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Linha presa pelo legado estoura o tempo; solta, é aplicada."""
    orquestrador.processar(_corpo(outbox.adicionar(acao="INSERIR")))
    payload = {**PAYLOAD_TIPO_CALENDARIO, "nome": "Novo nome"}
    corpo = _corpo(outbox.adicionar(sequencia=2, payload=payload))
    banco = connection.settings_dict

    with psycopg.connect(
        dbname=banco["NAME"],
        user=banco["USER"],
        password=banco["PASSWORD"],
        host=banco["HOST"],
        port=banco["PORT"],
    ) as legado:
        legado.execute("SELECT 1 FROM public.tipo_calendario FOR UPDATE")
        with pytest.raises(OperationalError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '200ms'")
            orquestrador.processar(corpo)

    assert _linhas()[0]["nome"] == "Calendário 2027"
    assert ControleSincronizacao.objects.get().ultima_sequencia == 1
    assert orquestrador.processar(corpo) is Decisao.APLICAR
    assert _linhas()[0]["nome"] == "Novo nome"


def test_queda_do_banco_nao_grava_e_a_nova_tentativa_aplica(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Conexão perdida antes do commit desfaz tudo; depois, é aplicada."""
    corpo = _corpo(outbox.adicionar(acao="INSERIR"))
    com_queda = OrquestradorSincronizacao(
        repositorio_outbox=outbox, repositorio_legado=LegadoQueCai()
    )

    with pytest.raises(OperationalError):
        com_queda.processar(corpo)
    close_old_connections()

    assert _linhas() == []
    assert not ControleSincronizacao.objects.exists()
    assert orquestrador.processar(corpo) is Decisao.APLICAR
    assert len(_linhas()) == 1
