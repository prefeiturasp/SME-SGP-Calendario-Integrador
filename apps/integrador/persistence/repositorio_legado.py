"""Repositório do legado (SGP_DB)."""

import logging
from collections import deque
from typing import Any, Protocol
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connections

from apps.integrador.constants import ModoGravacao
from apps.integrador.domain.excecoes import (
    EstruturaLegadoError,
    ReferenciaNaoEncontradaError,
    RegistroLegadoNaoEncontradoError,
)
from apps.integrador.persistence.estrutura_legado import (
    EstruturaTabela,
    obter_estrutura,
)
from apps.integrador.persistence.queries import (
    montar_busca_id,
    montar_exclusao_fisica,
    montar_exclusao_logica,
    montar_upsert,
)
from apps.integrador.persistence.regras_legado import (
    COLUNA_CODIGO_EOL,
    COLUNAS_OPCIONAIS,
    COLUNAS_REPASSADAS,
)

logger = logging.getLogger(__name__)


class RepositorioLegado(Protocol):
    """Contrato de gravação nas tabelas do legado."""

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Insere a linha ou atualiza a de mesmo ``codigo_uuid``.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado, com o
                ``codigo_uuid``.
            referencias: Coluna de chave estrangeira → ``codigo_uuid`` do
                registro apontado.
        """

    def excluir(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Exclui a linha do legado.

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

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Insere a linha ou atualiza a de mesmo ``codigo_uuid``.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado, com o
                ``codigo_uuid``.
            referencias: Coluna de chave estrangeira → ``codigo_uuid`` do
                registro apontado, gravado com o id do legado.

        A chave para ``dre`` ou ``ue`` vem com o código EOL em ``dados`` e
        também é gravada com o id do legado.

        Raises:
            EstruturaLegadoError: Se a tabela ou uma coluna não existir no
                legado, ou se uma chave estrangeira vier sem
                ``codigo_uuid``.
            ReferenciaNaoEncontradaError: Se o registro apontado ainda não
                estiver no legado.
        """
        estrutura = obter_estrutura(tabela)
        self._validar_colunas(tabela, estrutura, dados, referencias)
        linha = {
            coluna: valor
            for coluna, valor in dados.items()
            if coluna in estrutura.colunas
        }
        for coluna, apontada in estrutura.referencias.items():
            if apontada in COLUNA_CODIGO_EOL and linha.get(coluna) is not None:
                linha[coluna] = self._obter_id(
                    apontada, COLUNA_CODIGO_EOL[apontada], str(linha[coluna])
                )
        for coluna, codigo_uuid in referencias.items():
            linha[coluna] = (
                None
                if codigo_uuid is None
                else self._obter_id(
                    estrutura.referencias[coluna], "codigo_uuid", codigo_uuid
                )
            )
        comando = montar_upsert(
            settings.SCHEMA_TABELAS_LEGADO, tabela, list(linha)
        )
        with connections["default"].cursor() as cursor:
            cursor.execute(comando, list(linha.values()))
        logger.info(
            "Gravação no legado: upsert em %s, codigo_uuid %s.",
            tabela,
            dados["codigo_uuid"],
        )

    def excluir(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Exclui a linha: lógica ou, sem a coluna ``excluido``, física.

        Args:
            tabela: Tabela do legado.
            codigo_uuid: Identidade do registro.
            auditoria: Colunas com data e autoria da exclusão.

        Raises:
            EstruturaLegadoError: Se a tabela não existir no legado.
            RegistroLegadoNaoEncontradoError: Se não houver linha para a
                exclusão lógica.
        """
        estrutura = obter_estrutura(tabela)
        if "excluido" in estrutura.colunas:
            self._excluir_logicamente(tabela, codigo_uuid, auditoria)
        else:
            self._excluir_fisicamente(tabela, codigo_uuid)

    @staticmethod
    def _validar_colunas(
        tabela: str,
        estrutura: EstruturaTabela,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Recusa o que seria gravado errado ou perdido no legado.

        Args:
            tabela: Tabela do legado.
            estrutura: Estrutura da tabela.
            dados: Colunas da linha.
            referencias: Chaves estrangeiras com ``codigo_uuid``.

        Raises:
            EstruturaLegadoError: Se uma coluna não existir, ou se uma
                chave estrangeira não puder ser traduzida.
        """
        inexistentes = sorted(
            (dados.keys() | referencias.keys())
            - estrutura.colunas
            - COLUNAS_OPCIONAIS
        )
        if inexistentes:
            raise EstruturaLegadoError(
                f"{tabela} sem as colunas {inexistentes} no legado."
            )
        sem_tabela = sorted(referencias.keys() - estrutura.referencias.keys())
        if sem_tabela:
            raise EstruturaLegadoError(
                f"{tabela}: tabela apontada por {sem_tabela} desconhecida."
            )
        sem_uuid = sorted(
            coluna
            for coluna, apontada in estrutura.referencias.items()
            if coluna not in COLUNAS_REPASSADAS
            and apontada not in COLUNA_CODIGO_EOL
            and dados.get(coluna) is not None
        )
        if sem_uuid:
            raise EstruturaLegadoError(
                f"Payload de {tabela} sem o codigo_uuid de {sem_uuid}."
            )

    @staticmethod
    def _obter_id(tabela: str, coluna: str, valor: UUID | str) -> int:
        """Busca o id do legado de um registro apontado.

        Args:
            tabela: Tabela apontada.
            coluna: Coluna que identifica o registro: ``codigo_uuid`` ou a
                do código EOL.
            valor: Identidade do registro apontado.

        Returns:
            Id do registro no legado.

        Raises:
            ReferenciaNaoEncontradaError: Se o registro não existir.
        """
        comando = montar_busca_id(
            settings.SCHEMA_TABELAS_LEGADO, tabela, coluna
        )
        with connections["default"].cursor() as cursor:
            cursor.execute(comando, [valor])
            linha = cursor.fetchone()
        if linha is None:
            raise ReferenciaNaoEncontradaError(
                f"{tabela} sem o {coluna} {valor} no legado."
            )
        return int(linha[0])

    @staticmethod
    def _excluir_logicamente(
        tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Marca a linha como excluída, com a data e a autoria."""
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

    @staticmethod
    def _excluir_fisicamente(tabela: str, codigo_uuid: UUID) -> None:
        """Apaga a linha; se o legado já a apagou, não há o que fazer."""
        comando = montar_exclusao_fisica(
            settings.SCHEMA_TABELAS_LEGADO, tabela
        )
        with connections["default"].cursor() as cursor:
            cursor.execute(comando, [codigo_uuid])
            apagadas = cursor.rowcount
        logger.info(
            "Gravação no legado: exclusão física em %s, codigo_uuid %s, "
            "%s linha(s).",
            tabela,
            codigo_uuid,
            apagadas,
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

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Simula o upsert de uma linha.

        Args:
            tabela: Tabela do legado.
            dados: Colunas da linha, já no formato do legado.
            referencias: Coluna de chave estrangeira → ``codigo_uuid`` do
                registro apontado.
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
                "referencias": dict(referencias),
            }
        )

    def excluir(
        self, tabela: str, codigo_uuid: UUID, auditoria: dict[str, Any]
    ) -> None:
        """Simula a exclusão de uma linha.

        Args:
            tabela: Tabela do legado.
            codigo_uuid: Identidade do registro.
            auditoria: Colunas com data e autoria da exclusão.
        """
        logger.info(
            "Gravação simulada no legado: exclusão em %s, codigo_uuid %s.",
            tabela,
            codigo_uuid,
        )
        self.gravacoes.append(
            {
                "operacao": "excluir",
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
