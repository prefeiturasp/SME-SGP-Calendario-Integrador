"""Repositório real do legado com a conexão simulada.

Confere as decisões e os comandos sem PostgreSQL; a gravação de fato é
validada em ``test_gravacao_legado`` e ``test_referencias_legado``.
"""

from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from django.db import connections

from apps.integrador.domain.excecoes import (
    EstruturaLegadoError,
    ReferenciaNaoEncontradaError,
    RegistroLegadoNaoEncontradoError,
)
from apps.integrador.persistence.estrutura_legado import obter_estrutura
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoReal,
)
from apps.integrador.tests.dados import CODIGO_UUID

UUID_CALENDARIO = uuid4()

ESTRUTURA_EVENTO = [
    ("id", None),
    ("nome", None),
    ("tipo_calendario_id", "tipo_calendario"),
    ("tipo_evento_id", None),
    ("bimestre_id", None),
    ("excluido", None),
    ("codigo_uuid", None),
]
ESTRUTURA_SEM_EXCLUIDO = [("id", None), ("codigo_uuid", None)]
ESTRUTURA_REABERTURA = [
    ("id", None),
    ("descricao", None),
    ("dre_id", "dre"),
    ("ue_id", "ue"),
    ("codigo_uuid", None),
]


@pytest.fixture
def cursor(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Cursor simulado da conexão com o legado."""
    simulado = MagicMock()
    simulado.fetchall.return_value = ESTRUTURA_EVENTO
    contexto = MagicMock()
    contexto.return_value.__enter__.return_value = simulado
    contexto.return_value.__exit__.return_value = False
    monkeypatch.setattr(connections["default"], "cursor", contexto)
    return simulado


def _ultimo_comando(cursor: MagicMock) -> tuple[str, list[Any]]:
    """Devolve o SQL e os parâmetros da última execução."""
    comando, parametros = cursor.execute.call_args.args
    return comando.as_string(None), parametros


def test_estrutura_junta_constraints_e_referencias_conhecidas(
    cursor: MagicMock,
) -> None:
    """A chave sem constraint no legado também é reconhecida."""
    estrutura = obter_estrutura("evento")

    assert estrutura.colunas == {coluna for coluna, _ in ESTRUTURA_EVENTO}
    assert estrutura.referencias == {
        "tipo_calendario_id": "tipo_calendario",
        "tipo_evento_id": "evento_tipo",
    }


def test_estrutura_de_tabela_inexistente(cursor: MagicMock) -> None:
    """Tabela fora do catálogo é recusada."""
    cursor.fetchall.return_value = []

    with pytest.raises(EstruturaLegadoError, match="não existe"):
        obter_estrutura("tabela_nova")


def test_upsert_traduz_as_chaves(cursor: MagicMock) -> None:
    """Grava o id do legado, a chave nula e só as colunas existentes."""
    cursor.fetchone.return_value = (700,)

    RepositorioLegadoReal().inserir_ou_atualizar(
        "evento",
        {"nome": "Natal", "criado_rf": "1", "codigo_uuid": CODIGO_UUID},
        {"tipo_calendario_id": UUID_CALENDARIO, "tipo_evento_id": None},
    )

    busca, parametros_busca = cursor.execute.call_args_list[1].args
    assert busca.as_string(None) == (
        'SELECT id FROM "public"."tipo_calendario" '
        'WHERE "codigo_uuid" = %s ORDER BY id LIMIT 1'
    )
    assert parametros_busca == [UUID_CALENDARIO]
    comando, parametros = _ultimo_comando(cursor)
    assert comando.startswith(
        'INSERT INTO "public"."evento" ("nome", "codigo_uuid", '
        '"tipo_calendario_id", "tipo_evento_id") VALUES'
    )
    assert parametros == ["Natal", CODIGO_UUID, 700, None]


@pytest.mark.parametrize("ue_id", ["094765", None])
def test_dre_e_ue_pelo_codigo_eol(
    cursor: MagicMock, ue_id: str | None
) -> None:
    """Grava o id do legado achado pelo código EOL; o nulo fica nulo."""
    cursor.fetchall.return_value = ESTRUTURA_REABERTURA
    cursor.fetchone.side_effect = [(2,), (35,)]

    RepositorioLegadoReal().inserir_ou_atualizar(
        "fechamento_reabertura",
        {"dre_id": 108100, "ue_id": ue_id, "codigo_uuid": CODIGO_UUID},
        {},
    )

    buscas = [
        (chamada.args[0].as_string(None), chamada.args[1])
        for chamada in cursor.execute.call_args_list[1:-1]
    ]
    esperadas = [
        (
            'SELECT id FROM "public"."dre" WHERE "dre_id" = %s '
            "ORDER BY id LIMIT 1",
            ["108100"],
        ),
        (
            'SELECT id FROM "public"."ue" WHERE "ue_id" = %s '
            "ORDER BY id LIMIT 1",
            ["094765"],
        ),
    ]
    assert buscas == esperadas[: 2 if ue_id else 1]
    assert _ultimo_comando(cursor)[1] == [
        2,
        35 if ue_id else None,
        CODIGO_UUID,
    ]


def test_codigo_eol_ausente_impede_a_gravacao(cursor: MagicMock) -> None:
    """DRE fora do legado vai para o retry, como as outras chaves."""
    cursor.fetchall.return_value = ESTRUTURA_REABERTURA
    cursor.fetchone.return_value = None

    with pytest.raises(ReferenciaNaoEncontradaError, match="108100"):
        RepositorioLegadoReal().inserir_ou_atualizar(
            "fechamento_reabertura",
            {"dre_id": "108100", "codigo_uuid": CODIGO_UUID},
            {},
        )

    assert _ultimo_comando(cursor)[0].startswith("SELECT id")


def test_referencia_ausente_impede_a_gravacao(cursor: MagicMock) -> None:
    """Sem o registro apontado, o upsert não é executado."""
    cursor.fetchone.return_value = None

    with pytest.raises(ReferenciaNaoEncontradaError, match="tipo_calendario"):
        RepositorioLegadoReal().inserir_ou_atualizar(
            "evento",
            {"codigo_uuid": CODIGO_UUID},
            {"tipo_calendario_id": UUID_CALENDARIO},
        )

    assert _ultimo_comando(cursor)[0].startswith("SELECT id")


@pytest.mark.parametrize(
    ("dados", "referencias", "mensagem"),
    [
        ({"cor": "azul"}, {}, "sem as colunas"),
        ({}, {"bimestre_id": UUID_CALENDARIO}, "desconhecida"),
        ({"tipo_calendario_id": 3}, {}, "sem o codigo_uuid"),
    ],
)
def test_payload_incompativel_e_recusado(
    cursor: MagicMock,
    dados: dict[str, Any],
    referencias: dict[str, UUID | None],
    mensagem: str,
) -> None:
    """Só a leitura da estrutura chega ao banco."""
    with pytest.raises(EstruturaLegadoError, match=mensagem):
        RepositorioLegadoReal().inserir_ou_atualizar(
            "evento", {"codigo_uuid": CODIGO_UUID, **dados}, referencias
        )

    cursor.execute.assert_called_once()


def test_exclusao_logica(cursor: MagicMock) -> None:
    """Com a coluna ``excluido``, marca a linha e grava a autoria."""
    cursor.rowcount = 1

    RepositorioLegadoReal().excluir(
        "evento", CODIGO_UUID, {"alterado_por": "Maria"}
    )

    comando, parametros = _ultimo_comando(cursor)
    assert comando.startswith('UPDATE "public"."evento" SET excluido = true')
    assert parametros == ["Maria", CODIGO_UUID]


def test_exclusao_logica_sem_linha(cursor: MagicMock) -> None:
    """Registro ausente no legado é erro, não exclusão aplicada."""
    cursor.rowcount = 0

    with pytest.raises(RegistroLegadoNaoEncontradoError):
        RepositorioLegadoReal().excluir("evento", CODIGO_UUID, {})


@pytest.mark.parametrize("apagadas", [0, 1])
def test_exclusao_fisica(cursor: MagicMock, apagadas: int) -> None:
    """Sem ``excluido``, apaga; linha já apagada conta como aplicada."""
    cursor.fetchall.return_value = ESTRUTURA_SEM_EXCLUIDO
    cursor.rowcount = apagadas

    RepositorioLegadoReal().excluir("evento", CODIGO_UUID, {})

    assert _ultimo_comando(cursor) == (
        'DELETE FROM "public"."evento" WHERE codigo_uuid = %s',
        [CODIGO_UUID],
    )
