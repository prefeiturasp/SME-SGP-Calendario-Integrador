"""Chaves estrangeiras e diferenças de estrutura na gravação real.

Só roda no PostgreSQL (``make test-postgres``).
"""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from django.conf import settings
from django.db import connection

from apps.integrador.constants import Decisao
from apps.integrador.domain.excecoes import (
    EstruturaLegadoError,
    ReferenciaNaoEncontradaError,
)
from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoReal,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.tests.dados import CODIGO_UUID, OutboxEmMemoria

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        "postgresql" not in settings.DATABASES["default"]["ENGINE"],
        reason="Precisa de PostgreSQL: rode com make test-postgres.",
    ),
]

UUID_CALENDARIO = uuid4()
UUID_TIPO_EVENTO = uuid4()
UUID_REABERTURA = uuid4()
UUID_REABERTURA_NOVA = uuid4()
ID_CALENDARIO = 700
ID_TIPO_EVENTO = 800
ID_REABERTURA = 900

CRIAR_TABELAS = """
CREATE TABLE public.dre (
    id int8 GENERATED ALWAYS AS IDENTITY (START WITH 20) PRIMARY KEY,
    dre_id varchar(15) NULL
);
CREATE TABLE public.ue (
    id int8 GENERATED ALWAYS AS IDENTITY (START WITH 30) PRIMARY KEY,
    ue_id varchar(15) NULL,
    dre_id int8 NULL REFERENCES public.dre (id)
);
INSERT INTO public.dre (dre_id) VALUES ('108100'), ('108600');
INSERT INTO public.ue (ue_id, dre_id) VALUES ('094765', 21);
CREATE TABLE public.tipo_calendario (
    id int8 GENERATED ALWAYS AS IDENTITY (START WITH 700) PRIMARY KEY,
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
);
CREATE TABLE public.evento_tipo (
    id int8 GENERATED ALWAYS AS IDENTITY (START WITH 800) PRIMARY KEY,
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
);
CREATE TABLE public.evento (
    id int8 GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome varchar(200) NOT NULL,
    tipo_calendario_id int8 NOT NULL REFERENCES public.tipo_calendario (id),
    tipo_evento_id int8 NOT NULL,
    evento_pai_id int8 NULL REFERENCES public.evento (id),
    dre_id varchar(15) NULL,
    excluido boolean NOT NULL DEFAULT false,
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
);
CREATE TABLE public.fechamento_reabertura (
    id int8 GENERATED ALWAYS AS IDENTITY (START WITH 900) PRIMARY KEY,
    dre_id int8 NULL REFERENCES public.dre (id),
    ue_id int8 NULL REFERENCES public.ue (id),
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
);
CREATE TABLE public.fechamento_reabertura_bimestre (
    id int8 GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fechamento_reabertura_id int8 NOT NULL
        REFERENCES public.fechamento_reabertura (id),
    bimestre int NOT NULL,
    codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE
);
"""

REMOVER_TABELAS = """
DROP TABLE public.fechamento_reabertura_bimestre,
    public.fechamento_reabertura, public.evento, public.evento_tipo,
    public.tipo_calendario, public.ue, public.dre
"""

INCLUIR = {
    "tipo_calendario": (
        "INSERT INTO public.tipo_calendario (codigo_uuid) VALUES (%s)"
    ),
    "evento_tipo": "INSERT INTO public.evento_tipo (codigo_uuid) VALUES (%s)",
    "fechamento_reabertura": (
        "INSERT INTO public.fechamento_reabertura (codigo_uuid) VALUES (%s)"
    ),
}

PAYLOAD_EVENTO: dict[str, Any] = {
    "id": 10,
    "nome": "Natal",
    "tipo_calendario_id": 3,
    "tipo_calendario_codigo_uuid": str(UUID_CALENDARIO),
    "tipo_evento_id": 4,
    "tipo_evento_codigo_uuid": str(UUID_TIPO_EVENTO),
    "evento_pai_id": None,
    "evento_pai_codigo_uuid": None,
    "dre_id": "108600",
    "excluido": False,
    "codigo_uuid": str(CODIGO_UUID),
}

PAYLOAD_BIMESTRE: dict[str, Any] = {
    "id": 10,
    "reabertura_id": 5,
    "reabertura_codigo_uuid": str(UUID_REABERTURA),
    "bimestre": 2,
    "excluido": False,
    "alterado_por": None,
    "codigo_uuid": str(CODIGO_UUID),
}


@pytest.fixture(autouse=True)
def tabelas_legado() -> Iterator[None]:
    """Cria as tabelas e os registros apontados, menos o calendário."""
    with connection.cursor() as cursor:
        cursor.execute(CRIAR_TABELAS)
        _incluir("evento_tipo", UUID_TIPO_EVENTO)
        _incluir("fechamento_reabertura", UUID_REABERTURA)
    yield
    with connection.cursor() as cursor:
        cursor.execute(REMOVER_TABELAS)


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


def _incluir(tabela: str, codigo_uuid: UUID) -> None:
    """Inclui um registro que só tem id e ``codigo_uuid``."""
    with connection.cursor() as cursor:
        cursor.execute(INCLUIR[tabela], [codigo_uuid])


def _consultar(consulta: str) -> list[tuple[Any, ...]]:
    """Lê as linhas de uma consulta no legado."""
    with connection.cursor() as cursor:
        cursor.execute(consulta)
        return list(cursor.fetchall())


def _corpo(transaction_id: UUID) -> dict[str, str]:
    """Corpo da mensagem publicada pelo Microsserviço."""
    return {"transaction_id": str(transaction_id)}


def test_grava_as_chaves_com_o_id_do_legado(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Com ou sem constraint; a nula fica nula e a DRE é repassada."""
    _incluir("tipo_calendario", UUID_CALENDARIO)

    orquestrador.processar(
        _corpo(outbox.adicionar(tabela="evento", payload=PAYLOAD_EVENTO))
    )

    assert _consultar(
        "SELECT tipo_calendario_id, tipo_evento_id, evento_pai_id, dre_id "
        "FROM public.evento"
    ) == [(ID_CALENDARIO, ID_TIPO_EVENTO, None, "108600")]


def test_dre_e_ue_pelo_codigo_eol(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """A reabertura grava o id interno de DRE e UE; o evento, o código."""
    _incluir("tipo_calendario", UUID_CALENDARIO)
    orquestrador.processar(
        _corpo(outbox.adicionar(tabela="evento", payload=PAYLOAD_EVENTO))
    )
    orquestrador.processar(
        _corpo(
            outbox.adicionar(
                tabela="fechamento_reabertura",
                registro_id=11,
                codigo_uuid=UUID_REABERTURA_NOVA,
                payload={
                    "dre_id": "108600",
                    "ue_id": "094765",
                    "codigo_uuid": str(UUID_REABERTURA_NOVA),
                },
            )
        )
    )

    assert _consultar(
        "SELECT dre_id, ue_id FROM public.fechamento_reabertura "
        "WHERE dre_id IS NOT NULL"
    ) == [(21, 30)]
    assert _consultar("SELECT dre_id FROM public.evento") == [("108600",)]


def test_codigo_eol_fora_do_legado(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Fica no retry até a UE chegar ao legado."""
    with pytest.raises(ReferenciaNaoEncontradaError, match="999999"):
        orquestrador.processar(
            _corpo(
                outbox.adicionar(
                    tabela="fechamento_reabertura",
                    payload={"dre_id": "108600", "ue_id": "999999"},
                )
            )
        )

    assert not ControleSincronizacao.objects.exists()


def test_referencia_ausente_e_aplicada_depois(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Espera o calendário chegar ao legado, sem avançar o controle."""
    corpo = _corpo(outbox.adicionar(tabela="evento", payload=PAYLOAD_EVENTO))

    with pytest.raises(ReferenciaNaoEncontradaError):
        orquestrador.processar(corpo)
    assert not ControleSincronizacao.objects.exists()

    _incluir("tipo_calendario", UUID_CALENDARIO)
    assert orquestrador.processar(corpo) is Decisao.APLICAR
    assert len(_consultar("SELECT id FROM public.evento")) == 1


@pytest.mark.parametrize("campo", ["tipo_calendario", "tipo_evento"])
def test_chave_sem_codigo_uuid_e_recusada(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    campo: str,
) -> None:
    """O id do Microsserviço nunca é gravado como se fosse do legado."""
    _incluir("tipo_calendario", UUID_CALENDARIO)
    payload = dict(PAYLOAD_EVENTO)
    del payload[f"{campo}_codigo_uuid"]

    with pytest.raises(EstruturaLegadoError, match=f"{campo}_id"):
        orquestrador.processar(
            _corpo(outbox.adicionar(tabela="evento", payload=payload))
        )

    assert _consultar("SELECT id FROM public.evento") == []


def test_referencia_para_tabela_desconhecida(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Sem saber a tabela apontada, não há como traduzir."""
    payload = {"bimestre_id": 1, "bimestre_codigo_uuid": str(uuid4())}
    with connection.cursor() as cursor:
        cursor.execute("ALTER TABLE public.evento ADD bimestre_id int8")

    with pytest.raises(EstruturaLegadoError, match="desconhecida"):
        orquestrador.processar(
            _corpo(outbox.adicionar(tabela="evento", payload=payload))
        )


@pytest.mark.parametrize("acao", ["INSERIR", "ALTERAR", "EXCLUIR"])
def test_tabela_inexistente(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    acao: str,
) -> None:
    """É erro permanente: a mensagem vai para a DLQ."""
    with pytest.raises(EstruturaLegadoError, match="não existe"):
        orquestrador.processar(
            _corpo(
                outbox.adicionar(
                    tabela="tabela_nova", acao=acao, payload={"nome": "a"}
                )
            )
        )

    assert not ControleSincronizacao.objects.exists()


def test_coluna_inexistente(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Coluna de negócio sem destino não é descartada em silêncio."""
    with pytest.raises(EstruturaLegadoError, match="cor"):
        orquestrador.processar(
            _corpo(outbox.adicionar(tabela="evento", payload={"cor": "azul"}))
        )


def test_tabela_sem_excluido_apaga_a_linha(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """Inclui sem as colunas que o legado não tem e apaga só a linha."""
    outra_linha = {
        **PAYLOAD_BIMESTRE,
        "bimestre": 3,
        "codigo_uuid": str(uuid4()),
    }
    tabela = "fechamento_reabertura_bimestre"
    orquestrador.processar(
        _corpo(outbox.adicionar(tabela=tabela, payload=PAYLOAD_BIMESTRE))
    )
    orquestrador.processar(
        _corpo(
            outbox.adicionar(
                tabela=tabela,
                registro_id=11,
                codigo_uuid=UUID(outra_linha["codigo_uuid"]),
                payload=outra_linha,
            )
        )
    )
    assert _consultar(
        "SELECT fechamento_reabertura_id, bimestre "
        "FROM public.fechamento_reabertura_bimestre"
    ) == [
        (ID_REABERTURA, 2),
        (ID_REABERTURA, 3),
    ]

    orquestrador.processar(
        _corpo(
            outbox.adicionar(
                tabela=tabela,
                acao="EXCLUIR",
                sequencia=2,
                payload={**PAYLOAD_BIMESTRE, "excluido": True},
            )
        )
    )

    assert _consultar(
        "SELECT bimestre FROM public.fechamento_reabertura_bimestre"
    ) == [(3,)]


def test_linha_ja_apagada_pelo_legado(
    orquestrador: OrquestradorSincronizacao, outbox: OutboxEmMemoria
) -> None:
    """A exclusão física conta como aplicada."""
    transaction_id = outbox.adicionar(
        tabela="fechamento_reabertura_bimestre",
        acao="EXCLUIR",
        payload=PAYLOAD_BIMESTRE,
    )

    assert orquestrador.processar(_corpo(transaction_id)) is Decisao.APLICAR
    assert ControleSincronizacao.objects.get().ultima_sequencia == 1
