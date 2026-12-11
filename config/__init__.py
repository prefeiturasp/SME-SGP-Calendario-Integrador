"""Configuração do projeto Django: settings, rotas, WSGI e Celery."""

from config.celery import app as celery_app

__all__ = ("celery_app",)
