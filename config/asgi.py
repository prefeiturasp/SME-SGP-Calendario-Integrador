"""Ponto de entrada ASGI do SME-SGP-Calendario-Integrador."""

import os

from django.core.asgi import get_asgi_application
from django.core.exceptions import ImproperlyConfigured

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Falha visivelmente na subida quando a chave não está configurada
if not os.environ.get("DJANGO_SECRET_KEY"):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY não configurada.")

application = get_asgi_application()
