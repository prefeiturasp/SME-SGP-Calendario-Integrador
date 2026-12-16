"""Configuração do app core."""

from django.apps import AppConfig
from sme_sidecar_sdk import runtime


class CoreConfig(AppConfig):
    """Registra o app core no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core"

    def ready(self) -> None:
        """Inicializa o SDK Sidecar, no web e no worker."""
        runtime.configure()
