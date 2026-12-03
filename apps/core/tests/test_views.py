"""Testes das rotas HTTP do integrador."""

from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.test import APIClient


def _nomes_das_rotas(
    padroes: list[URLPattern | URLResolver],
) -> set[str]:
    """Lista os nomes de todas as rotas, entrando nos ``include``.

    Args:
        padroes: Rotas de um URLconf.

    Returns:
        Nomes das rotas encontradas.
    """
    nomes: set[str] = set()
    for padrao in padroes:
        if isinstance(padrao, URLResolver):
            nomes |= _nomes_das_rotas(padrao.url_patterns)
        elif padrao.name:
            nomes.add(padrao.name)
    return nomes


def test_health_retorna_status_ok_sem_autenticacao() -> None:
    """O health é público e responde ``{"status": "ok"}``."""
    resposta = APIClient().get(reverse("health-check"))

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_rota_do_health_e_api_v1_health() -> None:
    """A rota do health é ``/api/v1/health/``."""
    assert reverse("health-check") == "/api/v1/health/"


def test_schema_documenta_so_o_health() -> None:
    """O schema OpenAPI é público e só documenta o health."""
    resposta = APIClient().get(reverse("schema"), {"format": "json"})

    assert resposta.status_code == 200
    assert list(resposta.json()["paths"]) == ["/api/v1/health/"]


def test_swagger_e_publico() -> None:
    """A Swagger UI responde sem autenticação."""
    resposta = APIClient().get(reverse("swagger-ui"))

    assert resposta.status_code == 200


def test_expoe_apenas_health_e_documentacao() -> None:
    """Sem endpoints de negócio: só health, schema e Swagger."""
    nomes = _nomes_das_rotas(get_resolver().url_patterns)

    assert nomes == {"health-check", "schema", "swagger-ui"}
