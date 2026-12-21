"""Configurações Django do SME-SGP-Calendario-Integrador.

Todo valor que muda entre ambientes vem de variáveis de ambiente.
As variáveis suportadas estão documentadas no ``.env.example``.
"""

import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def _ler_booleano(nome: str, padrao: str = "0") -> bool:
    """Lê uma variável de ambiente booleana.

    Args:
        nome: Nome da variável de ambiente.
        padrao: Valor usado quando a variável não está definida.

    Returns:
        True se o valor for ``1`` ou ``true`` (sem diferenciar
        maiúsculas), False caso contrário.
    """
    return os.environ.get(nome, padrao).strip().lower() in ("1", "true")


# Segurança. Sem DJANGO_SECRET_KEY o servidor não sobe: ver
# config/wsgi.py.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = _ler_booleano("DJANGO_DEBUG")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.integrador",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Bancos de dados.
#   default: SGP_DB (legado). O controle de sincronização fica no schema
#   do integrador; as tabelas do legado, em SCHEMA_TABELAS_LEGADO.
#   calendario: SGP_CALENDARIO_DB. Somente leitura da outbox.
ALIAS_BANCO_CALENDARIO = "calendario"
URL_BANCO_SGP_DB = os.environ.get("URL_BANCO_SGP_DB", "")
URL_BANCO_CALENDARIO = os.environ.get("URL_BANCO_CALENDARIO", "")
SCHEMA_CONTROLE_SINCRONIZACAO = os.environ.get(
    "SGP_DB_SCHEMA_CONTROLE_SINCRONIZACAO", "integrador_calendario"
)
SCHEMA_TABELAS_LEGADO = os.environ.get(
    "SGP_DB_SCHEMA_TABELAS_LEGADO", "public"
)
SCHEMA_CALENDARIO = os.environ.get("CALENDARIO_DB_SCHEMA", "calendario")

# Pool e timeouts, iguais nos dois bancos. Estourar um timeout é falha
# transitória: a mensagem vai para o retry.
DB_POOL_MINIMO = int(os.environ.get("DB_POOL_MINIMO", "1"))
DB_POOL_MAXIMO = int(os.environ.get("DB_POOL_MAXIMO", "4"))
DB_TIMEOUT_CONEXAO_SEGUNDOS = int(
    os.environ.get("DB_TIMEOUT_CONEXAO_SEGUNDOS", "10")
)
DB_TIMEOUT_CONSULTA_SEGUNDOS = int(
    os.environ.get("DB_TIMEOUT_CONSULTA_SEGUNDOS", "30")
)

_SQLITE_EM_MEMORIA = {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": ":memory:",
}


def _configurar_banco(url: str, schema: str) -> dict[str, Any]:
    """Monta a configuração Django de um banco PostgreSQL.

    Args:
        url: URL no formato
            ``postgresql://usuario:senha@host:porta/nome_banco``.
        schema: Schema colocado à frente do ``public`` no
            ``search_path`` da conexão.

    Returns:
        Dicionário de configuração do Django. Sem URL, retorna SQLite
        em memória.
    """
    if not url:
        return dict(_SQLITE_EM_MEMORIA)

    partes = urlparse(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": partes.path.lstrip("/"),
        "USER": unquote(partes.username or ""),
        "PASSWORD": unquote(partes.password or ""),
        "HOST": partes.hostname or "",
        "PORT": str(partes.port or ""),
        # Testa a conexão ao tirá-la do pool e troca a que caiu.
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "connect_timeout": DB_TIMEOUT_CONEXAO_SEGUNDOS,
            "options": (
                f"-c search_path={schema},public "
                f"-c statement_timeout={DB_TIMEOUT_CONSULTA_SEGUNDOS}s"
            ),
            "pool": {
                "min_size": DB_POOL_MINIMO,
                "max_size": DB_POOL_MAXIMO,
                "timeout": DB_TIMEOUT_CONEXAO_SEGUNDOS,
            },
        },
    }


# Testes (manage.py test ou pytest) usam SQLite em memória. Com
# TESTES_COM_POSTGRES=1, os dois bancos usam o PostgreSQL do .env, para
# os testes marcados com postgres.
EM_TESTE = "test" in sys.argv or "pytest" in sys.modules
TESTES_COM_POSTGRES = os.environ.get("TESTES_COM_POSTGRES") == "1"

if EM_TESTE:
    DATABASES = {
        "default": (
            _configurar_banco(URL_BANCO_SGP_DB, SCHEMA_CONTROLE_SINCRONIZACAO)
            if TESTES_COM_POSTGRES
            else dict(_SQLITE_EM_MEMORIA)
        ),
        ALIAS_BANCO_CALENDARIO: (
            _configurar_banco(URL_BANCO_CALENDARIO, SCHEMA_CALENDARIO)
            if TESTES_COM_POSTGRES
            else dict(_SQLITE_EM_MEMORIA)
        ),
    }
else:
    DATABASES = {
        "default": _configurar_banco(
            URL_BANCO_SGP_DB, SCHEMA_CONTROLE_SINCRONIZACAO
        ),
        ALIAS_BANCO_CALENDARIO: _configurar_banco(
            URL_BANCO_CALENDARIO, SCHEMA_CALENDARIO
        ),
    }

DATABASE_ROUTERS = ["config.routers.RoteadorBancos"]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Celery. O worker hospeda o consumidor das mensagens do Calendário;
# este projeto não publica tasks.
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = TIME_ZONE

# Topologia do RabbitMQ. Exchanges, fila principal e DLQ são as mesmas do
# Microsserviço, que publica o transaction_id; a fila de retry é só do
# integrador.
RABBITMQ_EXCHANGE = os.environ.get(
    "RABBITMQ_EXCHANGE", "sme.sgp.calendario.integracao"
)
RABBITMQ_ROUTING_KEY = os.environ.get(
    "RABBITMQ_ROUTING_KEY", "calendario.outbox.disponivel"
)
RABBITMQ_QUEUE = os.environ.get(
    "RABBITMQ_QUEUE", "sme.sgp.calendario.integrador.outbox"
)
RABBITMQ_DEAD_LETTER_EXCHANGE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_EXCHANGE", "sme.sgp.calendario.erros"
)
RABBITMQ_DEAD_LETTER_ROUTING_KEY = os.environ.get(
    "RABBITMQ_DEAD_LETTER_ROUTING_KEY", "calendario.outbox.erro"
)
RABBITMQ_DEAD_LETTER_QUEUE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_QUEUE", "sme.sgp.calendario.integrador.outbox.dlq"
)
RABBITMQ_RETRY_QUEUE = os.environ.get(
    "RABBITMQ_RETRY_QUEUE", "sme.sgp.calendario.integrador.outbox.retry"
)

# Gravação nas tabelas do legado: ``simulado`` só registra em log;
# ``real`` grava no SGP_DB.
MODO_GRAVACAO_LEGADO = os.environ.get("MODO_GRAVACAO_LEGADO", "simulado")

# Retentativas: quantas vezes uma mensagem volta pela fila de retry e
# quanto tempo ela espera lá antes de voltar à fila principal.
MAX_TENTATIVAS_SINCRONIZACAO = int(
    os.environ.get("MAX_TENTATIVAS_SINCRONIZACAO", "10")
)
ESPERA_RETENTATIVA_SEGUNDOS = int(
    os.environ.get("ESPERA_RETENTATIVA_SEGUNDOS", "30")
)

# API HTTP: só health e documentação, que liberam o acesso na própria
# view. Qualquer outra rota nasce bloqueada.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "SME-SGP-Calendario-Integrador API",
    "DESCRIPTION": (
        "Integrador do Calendário Escolar com o SGP legado. Executa como "
        "consumidor de mensagens e expõe apenas o health check."
    ),
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}
