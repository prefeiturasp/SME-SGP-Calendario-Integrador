"""Mensagem recebida do RabbitMQ e registro lido da outbox."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self
from uuid import UUID

from apps.integrador.constants import VERSOES_PAYLOAD_SUPORTADAS, Acao
from apps.integrador.domain.excecoes import MensagemInvalidaError


@dataclass(frozen=True)
class MensagemSincronizacao:
    """Mensagem publicada pelo Microsserviço Calendário.

    Attributes:
        transaction_id: Identificador do registro na outbox.
    """

    transaction_id: UUID

    @classmethod
    def de_corpo(cls, corpo: object) -> Self:
        """Cria a mensagem a partir do corpo JSON já decodificado.

        Args:
            corpo: Corpo da mensagem; esperado um objeto JSON.

        Returns:
            Mensagem com o ``transaction_id`` validado.

        Raises:
            MensagemInvalidaError: Se o corpo não for um objeto ou o
                ``transaction_id`` estiver ausente ou não for um UUID.
        """
        if not isinstance(corpo, dict):
            raise MensagemInvalidaError("O corpo não é um objeto JSON.")
        valor = corpo.get("transaction_id")
        if not isinstance(valor, str):
            raise MensagemInvalidaError("transaction_id ausente.")
        try:
            return cls(transaction_id=UUID(valor))
        except ValueError as erro:
            raise MensagemInvalidaError(
                "transaction_id não é um UUID."
            ) from erro


@dataclass(frozen=True)
class RegistroOutbox:
    """Registro da outbox do SGP_CALENDARIO_DB.

    Attributes:
        transaction_id: Identificador do registro na outbox.
        tabela: Tabela do legado alterada.
        registro_id: Chave do registro no Microsserviço. O legado gera a
            própria chave.
        codigo_uuid: Identidade do registro nos dois bancos.
        acao: Ação a aplicar no legado.
        sequencia: Ordem da alteração dentro do registro.
        versao_payload: Versão do formato do payload.
        payload: Estado completo da linha.
        criado_em: Momento em que a alteração foi gravada.
    """

    transaction_id: UUID
    tabela: str
    registro_id: int
    codigo_uuid: UUID
    acao: Acao
    sequencia: int
    versao_payload: int
    payload: dict[str, Any]
    criado_em: datetime

    def __post_init__(self) -> None:
        """Valida as regras do contrato da outbox.

        Raises:
            MensagemInvalidaError: Se algum campo violar o contrato.
        """
        if not self.tabela:
            raise MensagemInvalidaError("Tabela não informada.")
        if self.sequencia < 1:
            raise MensagemInvalidaError("A sequência deve ser >= 1.")
        if self.versao_payload not in VERSOES_PAYLOAD_SUPORTADAS:
            raise MensagemInvalidaError(
                f"Versão de payload {self.versao_payload} não suportada."
            )
        if not isinstance(self.payload, dict):
            raise MensagemInvalidaError("O payload não é um objeto JSON.")

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Self:
        """Cria o registro a partir de uma linha da outbox.

        Args:
            dados: Colunas da outbox, como devolvidas pela persistência.

        Returns:
            Registro validado.

        Raises:
            MensagemInvalidaError: Se faltar coluna ou algum valor for
                inválido.
        """
        try:
            return cls(
                transaction_id=UUID(str(dados["transaction_id"])),
                tabela=str(dados["tabela"]),
                registro_id=int(dados["registro_id"]),
                codigo_uuid=UUID(str(dados["codigo_uuid"])),
                acao=Acao(dados["acao"]),
                sequencia=int(dados["sequencia"]),
                versao_payload=int(dados["versao_payload"]),
                payload=dados["payload"],
                criado_em=dados["criado_em"],
            )
        except MensagemInvalidaError:
            raise
        except (KeyError, TypeError, ValueError) as erro:
            raise MensagemInvalidaError(
                f"Registro da outbox inválido: {erro!r}"
            ) from erro
