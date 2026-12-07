"""Testes da decisão de retentativa."""

from typing import Any

import pytest
from django.db import OperationalError

from apps.integrador.domain.excecoes import (
    LacunaSequenciaError,
    MensagemInvalidaError,
    OutboxNaoEncontradaError,
)
from apps.integrador.services.retentativas import (
    Destino,
    GerenciadorRetentativas,
    obter_tentativas,
)


@pytest.mark.parametrize(
    ("cabecalhos", "esperado"),
    [
        (None, 0),
        ({}, 0),
        ({"x-tentativas": 2}, 2),
        ({"x-tentativas": "3"}, 3),
        ({"x-tentativas": "abc"}, 0),
        ({"x-tentativas": -1}, 0),
    ],
)
def test_obter_tentativas(
    cabecalhos: dict[str, Any] | None, esperado: int
) -> None:
    """Lê o cabeçalho de tentativas com valor padrão zero."""
    assert obter_tentativas(cabecalhos) == esperado


@pytest.mark.parametrize(
    "erro",
    [
        LacunaSequenciaError(),
        OutboxNaoEncontradaError(),
        OperationalError(),
    ],
)
def test_erro_transitorio_vai_para_retry(erro: Exception) -> None:
    """Lacuna, outbox ausente e falha do banco voltam a ser tentados."""
    decisao = GerenciadorRetentativas(max_tentativas=3).decidir(
        erro, {"x-tentativas": 1}
    )

    assert decisao.destino is Destino.RETRY
    assert decisao.tentativas == 2


def test_erro_permanente_vai_para_falhas() -> None:
    """Mensagem fora do contrato vai direto para a fila de falhas."""
    decisao = GerenciadorRetentativas(max_tentativas=3).decidir(
        MensagemInvalidaError(), None
    )

    assert decisao.destino is Destino.FALHAS


def test_tentativas_esgotadas_vai_para_falhas() -> None:
    """Depois do limite, mesmo erro transitório vai para falhas."""
    gerenciador = GerenciadorRetentativas(max_tentativas=3)

    ultima = gerenciador.decidir(LacunaSequenciaError(), {"x-tentativas": 2})
    esgotada = gerenciador.decidir(LacunaSequenciaError(), {"x-tentativas": 3})

    assert ultima.destino is Destino.RETRY
    assert esgotada.destino is Destino.FALHAS
    assert esgotada.tentativas == 4
