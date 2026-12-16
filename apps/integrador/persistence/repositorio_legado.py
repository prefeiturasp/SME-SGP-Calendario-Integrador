"""Repositório do legado (SGP_DB)."""

import logging
from collections import deque
from typing import Any, Protocol
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connections

from apps.integrador.constants import ModoGravacao
from apps.integrador.domain.excecoes import RegistroLegadoNaoEncontradoError
from apps.integrador.persistence.queries import (
    montar_exclusao_logica,
    montar_upsert,
)

logger = logging.getLogger(__name__)


class RepositorioLegado(Protocol):
    """Contrato de gravação nas tabelas do legado."""

    def inserir_ou_atualizar(self, tabela: str, dados: dict[str, Any]) -> None:
        """Insere a linha ou atualiza a de mesmo ``codigo_uuid``.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado, com o
                ``codigo_uuid``.
        """

    def excluir_logicamente(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Marca a linha como excluída.

        Args:
            tabela: Tabela do legado.
            codigo_uuid: Identidade do registro.
            auditoria: Colunas com data e autoria da exclusão.
        """


class RepositorioLegadoReal:
    """Grava nas tabelas do SGP_DB.

    Usa a conexão ``default``, a mesma do controle de sequência, para as
    duas gravações ficarem na mesma transação.
    """

    def inserir_ou_atualizar(self, tabela: str, dados: dict[str, Any]) -> None:
        """Insere a linha ou atualiza a de mesmo ``codigo_uuid``.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado, com o
                ``codigo_uuid``.
        """
        comando = montar_upsert(
            settings.SCHEMA_TABELAS_LEGADO, tabela, list(dados)
        )
        with connections["default"].cursor() as cursor:
            cursor.execute(comando, list(dados.values()))
        logger.info(
            "Gravação no legado: upsert em %s, codigo_uuid %s.",
            tabela,
            dados["codigo_uuid"],
        )

    def excluir_logicamente(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Marca a linha como excluída.

        Args:
            tabela: Tabela do legado.
            codigo_uuid: Identidade do registro.
            auditoria: Colunas com data e autoria da exclusão.

        Raises:
            RegistroLegadoNaoEncontradoError: Se não houver linha com o
                ``codigo_uuid``.
        """
        comando = montar_exclusao_logica(
            settings.SCHEMA_TABELAS_LEGADO, tabela, list(auditoria)
        )
        with connections["default"].cursor() as cursor:
            cursor.execute(comando, [*auditoria.values(), codigo_uuid])
            encontrado = cursor.rowcount > 0
        if not encontrado:
            raise RegistroLegadoNaoEncontradoError(
                f"{tabela} sem o codigo_uuid {codigo_uuid} no legado."
            )
        logger.info(
            "Gravação no legado: exclusão lógica em %s, codigo_uuid %s.",
            tabela,
            codigo_uuid,
        )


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
            "Gravação simulada no legado: upsert em %s, codigo_uuid %s.",
            tabela,
            dados.get("codigo_uuid"),
        )
        self.gravacoes.append(
            {
                "operacao": "inserir_ou_atualizar",
                "tabela": tabela,
                "dados": dict(dados),
            }
        )

    def excluir_logicamente(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Simula a exclusão lógica de uma linha.

        Args:
            tabela: Tabela do legado.
            codigo_uuid: Identidade do registro.
            auditoria: Colunas com data e autoria da exclusão.
        """
        logger.info(
            "Gravação simulada no legado: exclusão lógica em %s, "
            "codigo_uuid %s.",
            tabela,
            codigo_uuid,
        )
        self.gravacoes.append(
            {
                "operacao": "excluir_logicamente",
                "tabela": tabela,
                "codigo_uuid": codigo_uuid,
                "auditoria": dict(auditoria),
            }
        )


def criar_repositorio_legado() -> RepositorioLegado:
    """Cria o repositório do modo em ``MODO_GRAVACAO_LEGADO``.

    Returns:
        Repositório real ou simulado.

    Raises:
        ImproperlyConfigured: Se o modo não existir.
    """
    try:
        modo = ModoGravacao(settings.MODO_GRAVACAO_LEGADO)
    except ValueError as erro:
        raise ImproperlyConfigured(
            "MODO_GRAVACAO_LEGADO deve ser 'simulado' ou 'real'."
        ) from erro
    logger.info("Gravação no legado em modo %s.", modo)
    if modo is ModoGravacao.REAL:
        return RepositorioLegadoReal()
    return RepositorioLegadoSimulado()
