"""Testes de inicialização: settings, bancos e Celery."""

import pytest
from django.conf import settings
from sme_sidecar_sdk import runtime

from config import celery_app
from config import settings as modulo_settings
from config.routers import RoteadorBancos


def test_sem_django_admin_nem_apps_de_autenticacao() -> None:
    """O projeto não instala o Django Admin nem auth/sessions."""
    proibidos = {
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.sessions",
    }

    assert proibidos.isdisjoint(settings.INSTALLED_APPS)


def test_configura_bancos_legado_e_calendario() -> None:
    """Existem os aliases ``default`` (SGP_DB) e ``calendario``."""
    assert set(settings.DATABASES) == {"default", "calendario"}


def test_testes_usam_sqlite_em_memoria() -> None:
    """Os testes não dependem de PostgreSQL."""
    for banco in settings.DATABASES.values():
        assert banco["ENGINE"] == "django.db.backends.sqlite3"


@pytest.mark.parametrize(
    ("banco", "esperado"),
    [("default", True), ("calendario", False)],
)
def test_router_so_migra_o_banco_default(banco: str, esperado: bool) -> None:
    """Migrations só rodam no SGP_DB; o banco do Calendário é só lido."""
    assert RoteadorBancos().allow_migrate(banco, "core") is esperado


def test_configurar_banco_sem_nome_usa_sqlite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem ``<prefixo>_NOME`` o banco cai para SQLite em memória."""
    monkeypatch.delenv("SGP_DB_NOME", raising=False)

    banco = modulo_settings._configurar_banco("SGP_DB", "integrador")

    assert banco["ENGINE"] == "django.db.backends.sqlite3"


def test_configurar_banco_le_variaveis_do_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Monta PostgreSQL com schema, pool e timeouts configurados."""
    valores = {
        "NOME": "nome",
        "USUARIO": "usuario",
        "SENHA": "valor-de-teste",
        "HOST": "host",
        "PORTA": "porta",
    }
    for sufixo, valor in valores.items():
        monkeypatch.setenv(f"CALENDARIO_DB_{sufixo}", valor)

    monkeypatch.setattr(modulo_settings, "DB_POOL_MINIMO", 2)
    monkeypatch.setattr(modulo_settings, "DB_POOL_MAXIMO", 6)
    monkeypatch.setattr(modulo_settings, "DB_TIMEOUT_CONEXAO_SEGUNDOS", 5)
    monkeypatch.setattr(modulo_settings, "DB_TIMEOUT_CONSULTA_SEGUNDOS", 20)

    banco = modulo_settings._configurar_banco("CALENDARIO_DB", "calendario")

    assert banco == {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "nome",
        "USER": "usuario",
        "PASSWORD": valores["SENHA"],
        "HOST": "host",
        "PORT": "porta",
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "connect_timeout": 5,
            "options": (
                "-c search_path=calendario,public -c statement_timeout=20s"
            ),
            "pool": {"min_size": 2, "max_size": 6, "timeout": 5},
        },
    }


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("1", True), ("true", True), (" TRUE ", True), ("0", False)],
)
def test_ler_booleano(
    monkeypatch: pytest.MonkeyPatch, valor: str, esperado: bool
) -> None:
    """Aceita ``1`` e ``true`` como verdadeiro."""
    monkeypatch.setenv("VARIAVEL_TESTE", valor)

    assert modulo_settings._ler_booleano("VARIAVEL_TESTE") is esperado


def test_app_celery_carrega_configuracao_do_django() -> None:
    """O app Celery lê as variáveis ``CELERY_`` do Django."""
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.accept_content == ["json"]
    assert celery_app.conf.timezone == "America/Sao_Paulo"


def test_sdk_sidecar_inicializa_com_o_django() -> None:
    """O ``ready()`` do core liga os logs estruturados do SDK."""
    estado = runtime.state()

    assert estado is not None
    assert estado.logging_enabled
