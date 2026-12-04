"""Repositório de leitura da outbox do SGP_CALENDARIO_DB."""

import json
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import connections

from apps.integrador.persistence.queries import (
    COLUNAS_OUTBOX,
    OBTER_OUTBOX_POR_TRANSACTION_ID,
)


class RepositorioOutbox:
    """Lê registros da outbox, somente leitura."""

    def obter_por_transaction_id(
        self, transaction_id: UUID
    ) -> dict[str, Any] | None:
        """Busca um registro da outbox pelo ``transaction_id``.

        Args:
            transaction_id: Identificador publicado na mensagem.

        Returns:
            Colunas do registro, com o ``payload`` já como dicionário, ou
            ``None`` se não existir.
        """
        conexao = connections[settings.ALIAS_BANCO_CALENDARIO]
        with conexao.cursor() as cursor:
            cursor.execute(
                OBTER_OUTBOX_POR_TRANSACTION_ID, [str(transaction_id)]
            )
            linha = cursor.fetchone()
        if linha is None:
            return None
        registro: dict[str, Any] = dict(
            zip(COLUNAS_OUTBOX, linha, strict=True)
        )
        if isinstance(registro["payload"], str):
            registro["payload"] = json.loads(registro["payload"])
        return registro
