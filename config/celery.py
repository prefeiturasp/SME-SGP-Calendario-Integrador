"""Aplicação Celery do SME-SGP-Calendario-Integrador.

O worker hospeda o consumidor das mensagens publicadas pelo
microsserviço do Calendário. A configuração vem do Django, nas
variáveis com prefixo ``CELERY_``.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("integrador")
app.config_from_object("django.conf:settings", namespace="CELERY")

# Consumidor das mensagens do Calendário. Registrado pelo caminho, em
# texto, para só ser importado quando o worker sobe, com o Django pronto.
app.steps["consumer"].add(
    "apps.integrador.consumers.consumidor:ConsumidorEventosCalendario"
)
