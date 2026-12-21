"""Orquestra a aplicação de um registro da outbox no legado."""

import logging

from django.db import transaction

from apps.integrador.constants import Acao, Decisao
from apps.integrador.domain.events import (
    MensagemSincronizacao,
    RegistroOutbox,
)
from apps.integrador.domain.excecoes import (
    IdentidadeRegistroError,
    LacunaSequenciaError,
    OutboxNaoEncontradaError,
)
from apps.integrador.domain.policies import PoliticaSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegado,
    criar_repositorio_legado,
)
from apps.integrador.persistence.repositorio_outbox import RepositorioOutbox
from apps.integrador.persistence.repository import (
    RepositorioControleSincronizacao,
)
from apps.integrador.services.mapeadores import obter_mapeador

logger = logging.getLogger(__name__)


class OrquestradorSincronizacao:
    """Aplica no legado, em ordem e sem duplicidade, um registro da outbox.

    Args:
        repositorio_outbox: Leitura da outbox.
        repositorio_controle: Controle da última sequência por registro.
        repositorio_legado: Gravação no legado.
    """

    def __init__(
        self,
        repositorio_outbox: RepositorioOutbox | None = None,
        repositorio_controle: RepositorioControleSincronizacao | None = None,
        repositorio_legado: RepositorioLegado | None = None,
    ) -> None:
        """Usa os repositórios informados ou os padrões."""
        self.repositorio_outbox = repositorio_outbox or RepositorioOutbox()
        self.repositorio_controle = (
            repositorio_controle or RepositorioControleSincronizacao()
        )
        self.repositorio_legado = (
            repositorio_legado or criar_repositorio_legado()
        )

    def processar(self, corpo: object) -> Decisao:
        """Processa o corpo de uma mensagem do RabbitMQ.

        A gravação no legado e o registro da sequência acontecem na mesma
        transação do SGP_DB.

        Args:
            corpo: Corpo JSON da mensagem, já decodificado.

        Returns:
            ``APLICAR`` se a alteração foi gravada; ``DESCARTAR`` se já
            tinha sido aplicada ou é antiga.

        Raises:
            MensagemInvalidaError: Se a mensagem ou o registro violar o
                contrato. Erro permanente.
            OutboxNaoEncontradaError: Se o ``transaction_id`` não estiver
                na outbox. Erro transitório.
            ReferenciaNaoEncontradaError: Se o registro apontado por uma
                chave estrangeira não estiver no legado. Erro transitório.
            RegistroLegadoNaoEncontradoError: Se o registro a excluir não
                existir no legado. Erro transitório.
            LacunaSequenciaError: Se faltar sequência anterior do mesmo
                registro.
        """
        mensagem = MensagemSincronizacao.de_corpo(corpo)
        dados = self.repositorio_outbox.obter_por_transaction_id(
            mensagem.transaction_id
        )
        if dados is None:
            raise OutboxNaoEncontradaError(
                f"transaction_id {mensagem.transaction_id} fora da outbox."
            )
        registro = RegistroOutbox.de_dict(dados)
        logger.info(
            "Outbox lida: %s %s, sequência %s.",
            registro.tabela,
            registro.registro_id,
            registro.sequencia,
        )
        mapeador = obter_mapeador(registro.tabela)

        with transaction.atomic(using="default"):
            controle = self.repositorio_controle.travar(
                registro.tabela, registro.registro_id, registro.codigo_uuid
            )
            if controle["codigo_uuid"] != registro.codigo_uuid:
                raise IdentidadeRegistroError(
                    f"codigo_uuid divergente em {registro.tabela} "
                    f"{registro.registro_id}."
                )
            decisao = PoliticaSincronizacao.decidir(
                controle["ultima_sequencia"], registro.sequencia
            )
            if decisao is Decisao.ADIAR:
                raise LacunaSequenciaError(
                    f"{registro.tabela} {registro.registro_id}: sequência "
                    f"{registro.sequencia}, última aplicada "
                    f"{controle['ultima_sequencia']}."
                )
            if decisao is Decisao.DESCARTAR:
                logger.info(
                    "Descartada: %s %s, sequência %s já aplicada "
                    "(última %s).",
                    registro.tabela,
                    registro.registro_id,
                    registro.sequencia,
                    controle["ultima_sequencia"],
                )
                return Decisao.DESCARTAR

            if registro.acao is Acao.EXCLUIR:
                self.repositorio_legado.excluir(
                    mapeador.tabela_legado,
                    registro.codigo_uuid,
                    mapeador.mapear_auditoria(registro),
                )
            else:
                self.repositorio_legado.inserir_ou_atualizar(
                    mapeador.tabela_legado,
                    mapeador.mapear(registro),
                    mapeador.mapear_referencias(registro),
                )
            self.repositorio_controle.registrar(
                registro.tabela,
                registro.registro_id,
                registro.sequencia,
                registro.transaction_id,
            )
        logger.info(
            "Aplicada: %s %s, sequência %s.",
            registro.tabela,
            registro.registro_id,
            registro.sequencia,
        )
        return Decisao.APLICAR
