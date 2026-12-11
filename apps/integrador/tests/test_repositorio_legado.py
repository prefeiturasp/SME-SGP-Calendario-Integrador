"""Testes do repositório do legado simulado."""

import logging

import pytest

from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoSimulado,
)


def test_inserir_ou_atualizar_registra_gravacao(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Guarda a gravação e registra no log só tabela e id."""
    repositorio = RepositorioLegadoSimulado()

    with caplog.at_level(logging.INFO):
        repositorio.inserir_ou_atualizar(
            "tipo_calendario", {"id": 10, "nome": "Calendário 2027"}
        )

    assert list(repositorio.gravacoes) == [
        {
            "operacao": "inserir_ou_atualizar",
            "tabela": "tipo_calendario",
            "dados": {"id": 10, "nome": "Calendário 2027"},
        }
    ]
    assert "tipo_calendario, id 10" in caplog.text
    assert "Calendário 2027" not in caplog.text


def test_excluir_logicamente_registra_gravacao() -> None:
    """Guarda a exclusão lógica."""
    repositorio = RepositorioLegadoSimulado()

    repositorio.excluir_logicamente("tipo_calendario", 10)

    assert list(repositorio.gravacoes) == [
        {
            "operacao": "excluir_logicamente",
            "tabela": "tipo_calendario",
            "id_registro": 10,
        }
    ]


def test_gravacoes_tem_limite() -> None:
    """A memória das gravações não cresce sem limite."""
    repositorio = RepositorioLegadoSimulado()

    for id_registro in range(repositorio.LIMITE_GRAVACOES + 5):
        repositorio.excluir_logicamente("tipo_calendario", id_registro)

    assert len(repositorio.gravacoes) == repositorio.LIMITE_GRAVACOES
    assert repositorio.gravacoes[0]["id_registro"] == 5
