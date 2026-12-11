"""Decide entre nova tentativa e fila de falhas."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from apps.integrador.domain.excecoes import MensagemInvalidaError

CABECALHO_TENTATIVAS = "x-tentativas"


class Destino(StrEnum):
    """Destino de uma mensagem que não foi aplicada."""

    RETRY = "RETRY"
    FALHAS = "FALHAS"


@dataclass(frozen=True)
class DecisaoRetentativa:
    """Resultado da análise de uma falha.

    Attributes:
        destino: Fila de retry ou fila de falhas.
        tentativas: Tentativas já feitas, contando esta.
    """

    destino: Destino
    tentativas: int


def obter_tentativas(cabecalhos: Mapping[str, Any] | None) -> int:
    """Lê do cabeçalho quantas vezes a mensagem foi para o retry.

    Args:
        cabecalhos: Cabeçalhos da mensagem AMQP.

    Returns:
        Número de tentativas; ``0`` se ausente ou inválido.
    """
    try:
        return max(int((cabecalhos or {})[CABECALHO_TENTATIVAS]), 0)
    except (KeyError, TypeError, ValueError):
        return 0


class GerenciadorRetentativas:
    """Classifica falhas e limita as novas tentativas.

    Args:
        max_tentativas: Quantas vezes uma mensagem pode ir para o retry.
    """

    def __init__(self, max_tentativas: int) -> None:
        """Guarda o limite de tentativas."""
        self.max_tentativas = max_tentativas

    @staticmethod
    def eh_permanente(erro: BaseException) -> bool:
        """Indica se repetir não resolve o erro.

        Args:
            erro: Erro do processamento.

        Returns:
            True para mensagem ou registro fora do contrato. Os demais
            erros, inclusive de banco, são transitórios.
        """
        return isinstance(erro, MensagemInvalidaError)

    def decidir(
        self, erro: BaseException, cabecalhos: Mapping[str, Any] | None
    ) -> DecisaoRetentativa:
        """Escolhe o destino da mensagem que falhou.

        Args:
            erro: Erro do processamento.
            cabecalhos: Cabeçalhos da mensagem AMQP.

        Returns:
            Destino e total de tentativas, contando esta.
        """
        tentativas = obter_tentativas(cabecalhos) + 1
        if self.eh_permanente(erro) or tentativas > self.max_tentativas:
            return DecisaoRetentativa(Destino.FALHAS, tentativas)
        return DecisaoRetentativa(Destino.RETRY, tentativas)
