"""Models do schema próprio do integrador no SGP_DB."""

from django.db import models


class ControleSincronizacao(models.Model):
    """Última sequência aplicada por registro do Calendário.

    Attributes:
        tabela: Tabela do legado.
        id_registro: Chave do registro no Microsserviço.
        codigo_uuid: Identidade do registro nos dois bancos.
        ultima_sequencia: Última sequência aplicada; ``0`` se nenhuma.
        ultimo_transaction_id: Registro da outbox aplicado por último.
        atualizado_em: Momento da última alteração do controle.
    """

    tabela = models.CharField(max_length=100)
    id_registro = models.BigIntegerField()
    codigo_uuid = models.UUIDField()
    ultima_sequencia = models.BigIntegerField(default=0)
    ultimo_transaction_id = models.UUIDField(null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        """Tabela e unicidade por registro."""

        db_table = "controle_sincronizacao"
        constraints = [
            models.UniqueConstraint(
                fields=["tabela", "id_registro"],
                name="uk_controle_sincronizacao_registro",
            ),
        ]

    def __str__(self) -> str:
        """Identifica o registro controlado."""
        return f"{self.tabela}:{self.id_registro}"
