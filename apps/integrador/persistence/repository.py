"""Repositório do controle de sincronização no SGP_DB."""

from typing import Any
from uuid import UUID

from django.utils import timezone

from apps.integrador.persistence.models import ControleSincronizacao


class RepositorioControleSincronizacao:
    """Lê e grava a última sequência aplicada por registro."""

    def travar(
        self, tabela: str, id_registro: int, codigo_uuid: UUID
    ) -> dict[str, Any]:
        """Cria o controle do registro, se faltar, e o trava.

        Deve ser chamado dentro de ``transaction.atomic``. No PostgreSQL,
        ``INSERT ... ON CONFLICT DO NOTHING`` seguido de
        ``SELECT ... FOR UPDATE`` serializa mensagens do mesmo registro
        até o fim da transação.

        Args:
            tabela: Tabela do legado.
            id_registro: Chave do registro no Microsserviço.
            codigo_uuid: Identidade do registro nos dois bancos.

        Returns:
            Dicionário com ``ultima_sequencia`` e ``codigo_uuid``.
        """
        ControleSincronizacao.objects.bulk_create(
            [
                ControleSincronizacao(
                    tabela=tabela,
                    id_registro=id_registro,
                    codigo_uuid=codigo_uuid,
                )
            ],
            ignore_conflicts=True,
        )
        controle = (
            ControleSincronizacao.objects.select_for_update()
            .values("ultima_sequencia", "codigo_uuid")
            .get(tabela=tabela, id_registro=id_registro)
        )
        return dict(controle)

    def registrar(
        self,
        tabela: str,
        id_registro: int,
        sequencia: int,
        transaction_id: UUID,
    ) -> None:
        """Grava a sequência aplicada no registro.

        Args:
            tabela: Tabela do legado.
            id_registro: Chave do registro no Microsserviço.
            sequencia: Sequência aplicada.
            transaction_id: Registro da outbox aplicado.
        """
        ControleSincronizacao.objects.filter(
            tabela=tabela, id_registro=id_registro
        ).update(
            ultima_sequencia=sequencia,
            ultimo_transaction_id=transaction_id,
            atualizado_em=timezone.now(),
        )
