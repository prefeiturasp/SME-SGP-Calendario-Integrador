"""Repositório do legado (SGP_DB)."""

import logging
from collections import deque
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class RepositorioLegado(Protocol):
    """Contrato de gravação nas tabelas do legado."""

    def inserir_ou_atualizar(self, tabela: str, dados: dict[str, Any]) -> None:
        """Insere a linha ou atualiza a existente.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado.
        """

    def excluir_logicamente(self, tabela: str, id_registro: int) -> None:
        """Marca a linha como excluída.

        Args:
            tabela: Tabela do legado.
            id_registro: Chave do registro no legado.
        """


class RepositorioLegadoSimulado:
    """Registra em log o que seria gravado no legado.

    Guarda as últimas gravações em memória para os testes.

    Attributes:
        gravacoes: Últimas gravações simuladas, da mais antiga à mais nova.
    """

    LIMITE_GRAVACOES = 1000

    def __init__(self) -> None:
        """Inicia sem gravações."""
        self.gravacoes: deque[dict[str, Any]] = deque(
            maxlen=self.LIMITE_GRAVACOES
        )

    def inserir_ou_atualizar(self, tabela: str, dados: dict[str, Any]) -> None:
        """Simula o upsert de uma linha.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado.
        """
        logger.info(
            "Gravação simulada no legado: upsert em %s, id %s.",
            tabela,
            dados.get("id"),
        )
        self.gravacoes.append(
            {
                "operacao": "inserir_ou_atualizar",
                "tabela": tabela,
                "dados": dict(dados),
            }
        )

    def excluir_logicamente(self, tabela: str, id_registro: int) -> None:
        """Simula a exclusão lógica de uma linha.

        Args:
            tabela: Tabela do legado.
            id_registro: Chave do registro no legado.
        """
        logger.info(
            "Gravação simulada no legado: exclusão lógica em %s, id %s.",
            tabela,
            id_registro,
        )
        self.gravacoes.append(
            {
                "operacao": "excluir_logicamente",
                "tabela": tabela,
                "id_registro": id_registro,
            }
        )
