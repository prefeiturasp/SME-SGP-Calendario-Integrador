"""Configuração do app integrador."""

from django.apps import AppConfig


class IntegradorConfig(AppConfig):
    """Registra o app integrador no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrador"
    verbose_name = "Integrador"
