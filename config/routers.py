"""Roteamento entre os bancos do integrador."""

from typing import Any


class RoteadorBancos:
    """Restringe as migrations ao banco ``default`` (SGP_DB).

    O banco ``calendario`` (SGP_CALENDARIO_DB) pertence ao microsserviço
    do Calendário e é só lido pelo integrador; nunca recebe migrations.
    """

    def allow_migrate(
        self,
        db: str,
        app_label: str,
        model_name: str | None = None,
        **hints: Any,
    ) -> bool:
        """Informa se uma migration pode rodar no banco.

        Args:
            db: Alias do banco de destino.
            app_label: App dono da migration.
            model_name: Model afetado, quando houver.
            **hints: Informações extras repassadas pelo Django.

        Returns:
            True apenas para o banco ``default``.
        """
        return db == "default"
