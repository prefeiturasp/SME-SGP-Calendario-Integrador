"""Testes do repositório do legado: simulado, SQL e escolha do modo."""

import logging

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from apps.integrador.persistence.queries import (
    montar_exclusao_logica,
    montar_upsert,
)
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoReal,
    RepositorioLegadoSimulado,
    criar_repositorio_legado,
)
from apps.integrador.tests.dados import CODIGO_UUID


def test_inserir_ou_atualizar_registra_gravacao(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Guarda a gravação e registra no log só tabela e codigo_uuid."""
    repositorio = RepositorioLegadoSimulado()

    with caplog.at_level(logging.INFO):
        repositorio.inserir_ou_atualizar(
            "tipo_calendario",
            {"codigo_uuid": CODIGO_UUID, "nome": "Calendário 2027"},
            {},
        )

    assert list(repositorio.gravacoes) == [
        {
            "operacao": "inserir_ou_atualizar",
            "tabela": "tipo_calendario",
            "dados": {"codigo_uuid": CODIGO_UUID, "nome": "Calendário 2027"},
            "referencias": {},
        }
    ]
    assert f"tipo_calendario, codigo_uuid {CODIGO_UUID}" in caplog.text
    assert "Calendário 2027" not in caplog.text


def test_excluir_logicamente_registra_gravacao() -> None:
    """Guarda a exclusão lógica."""
    repositorio = RepositorioLegadoSimulado()

    repositorio.excluir(
        "tipo_calendario", CODIGO_UUID, {"alterado_por": "Maria"}
    )

    assert list(repositorio.gravacoes) == [
        {
            "operacao": "excluir",
            "tabela": "tipo_calendario",
            "codigo_uuid": CODIGO_UUID,
            "auditoria": {"alterado_por": "Maria"},
        }
    ]


def test_gravacoes_tem_limite() -> None:
    """A memória das gravações não cresce sem limite."""
    repositorio = RepositorioLegadoSimulado()

    for numero in range(repositorio.LIMITE_GRAVACOES + 5):
        repositorio.inserir_ou_atualizar("evento", {"numero": numero}, {})

    assert len(repositorio.gravacoes) == repositorio.LIMITE_GRAVACOES
    assert repositorio.gravacoes[0]["dados"] == {"numero": 5}


def test_sql_do_upsert() -> None:
    """Conflito pelo codigo_uuid, que não é regravado."""
    comando = montar_upsert("public", "evento", ["nome", "codigo_uuid"])

    assert comando.as_string(None) == (
        'INSERT INTO "public"."evento" ("nome", "codigo_uuid") '
        "VALUES (%s, %s) ON CONFLICT (codigo_uuid) "
        'DO UPDATE SET "nome" = EXCLUDED."nome"'
    )


def test_sql_da_exclusao_logica() -> None:
    """Marca excluido e grava a auditoria."""
    comando = montar_exclusao_logica("public", "evento", ["alterado_por"])

    assert comando.as_string(None) == (
        'UPDATE "public"."evento" SET excluido = true, '
        '"alterado_por" = %s WHERE codigo_uuid = %s'
    )


def test_sql_escapa_identificadores() -> None:
    """Nome vindo da outbox nunca vira SQL."""
    comando = montar_exclusao_logica("public", 'evento"; DROP', [])

    assert '"public"."evento""; DROP"' in comando.as_string(None)


@pytest.mark.parametrize(
    ("modo", "classe"),
    [
        ("simulado", RepositorioLegadoSimulado),
        ("real", RepositorioLegadoReal),
    ],
)
def test_modo_de_gravacao(modo: str, classe: type) -> None:
    """``MODO_GRAVACAO_LEGADO`` escolhe o repositório."""
    with override_settings(MODO_GRAVACAO_LEGADO=modo):
        assert isinstance(criar_repositorio_legado(), classe)


def test_modo_de_gravacao_invalido() -> None:
    """Modo desconhecido impede o worker de subir."""
    with (
        override_settings(MODO_GRAVACAO_LEGADO="outro"),
        pytest.raises(ImproperlyConfigured, match="MODO_GRAVACAO_LEGADO"),
    ):
        criar_repositorio_legado()
