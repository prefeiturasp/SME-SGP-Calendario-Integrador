"""Dados de exemplo e outbox em memória usados nos testes do integrador."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from apps.integrador.persistence.repositorio_outbox import RepositorioOutbox

CODIGO_UUID = UUID("0b7e3c1a-2f4d-4e5b-8c6d-7e8f9a0b1c2d")

# Linha de tipo_calendario do Microsserviço, como vai no payload da outbox.
PAYLOAD_TIPO_CALENDARIO: dict[str, Any] = {
    "id": 10,
    "ano_letivo": 2027,
    "nome": "Calendário 2027",
    "situacao": True,
    "migrado": False,
    "semestre": None,
    "modalidade_id": 1,
    "periodo": 1,
    "excluido": False,
    "codigo_uuid": "0b7e3c1a-2f4d-4e5b-8c6d-7e8f9a0b1c2d",
    "criado_em": "2026-12-04T10:00:00-03:00",
    "criado_por": "Sistema",
    "criado_rf": "0",
    "alterado_em": None,
    "alterado_por": None,
    "alterado_rf": None,
}


class OutboxEmMemoria(RepositorioOutbox):
    """Substitui a outbox do SGP_CALENDARIO_DB nos testes."""

    def __init__(self) -> None:
        """Começa vazia."""
        self.registros: dict[UUID, dict[str, Any]] = {}

    def adicionar(self, **alteracoes: Any) -> UUID:
        """Inclui um registro de ``tipo_calendario`` e devolve o id."""
        transaction_id = uuid4()
        self.registros[transaction_id] = {
            "transaction_id": transaction_id,
            "tabela": "tipo_calendario",
            "registro_id": 10,
            "codigo_uuid": CODIGO_UUID,
            "acao": "ALTERAR",
            "sequencia": 1,
            "versao_payload": 1,
            "payload": dict(PAYLOAD_TIPO_CALENDARIO),
            "criado_em": datetime(2026, 12, 4, tzinfo=UTC),
            **alteracoes,
        }
        return transaction_id

    def obter_por_transaction_id(
        self, transaction_id: UUID
    ) -> dict[str, Any] | None:
        """Busca o registro pelo transaction_id."""
        return self.registros.get(transaction_id)
