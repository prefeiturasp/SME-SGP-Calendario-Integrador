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
        _app_label: str,
        **_hints: Any,
    ) -> bool:
        """Informa se uma migration pode rodar no banco.

        Args:
            db: Alias do banco de destino.
            _app_label: App dono da migration. Não usado.
            **_hints: ``model_name`` e outras informações repassadas pelo
                Django. Não usados.

        Returns:
            True apenas para o banco ``default``.
        """
        return db == "default"
