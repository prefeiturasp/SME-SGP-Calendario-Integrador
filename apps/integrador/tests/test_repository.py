"""Testes do repositório de controle de sincronização."""

from uuid import uuid4

import pytest
from django.db import transaction

from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repository import (
    RepositorioControleSincronizacao,
)

pytestmark = pytest.mark.django_db


def test_travar_cria_controle_zerado() -> None:
    """Registro sem controle começa com a sequência zero."""
    codigo_uuid = uuid4()

    with transaction.atomic():
        controle = RepositorioControleSincronizacao().travar(
            "tipo_calendario", 10, codigo_uuid
        )

    assert controle == {"ultima_sequencia": 0, "codigo_uuid": codigo_uuid}
    assert ControleSincronizacao.objects.count() == 1


def test_travar_nao_duplica_controle() -> None:
    """Travar de novo o mesmo registro não cria outra linha."""
    repositorio = RepositorioControleSincronizacao()
    codigo_uuid = uuid4()

    with transaction.atomic():
        repositorio.travar("tipo_calendario", 10, codigo_uuid)
        repositorio.travar("tipo_calendario", 10, codigo_uuid)

    assert ControleSincronizacao.objects.count() == 1


def test_registrar_grava_sequencia() -> None:
    """Registrar grava a sequência e o transaction_id aplicados."""
    repositorio = RepositorioControleSincronizacao()
    transaction_id = uuid4()

    with transaction.atomic():
        repositorio.travar("tipo_calendario", 10, uuid4())
        repositorio.registrar("tipo_calendario", 10, 1, transaction_id)

    with transaction.atomic():
        controle = repositorio.travar("tipo_calendario", 10, uuid4())

    assert controle["ultima_sequencia"] == 1
    assert (
        ControleSincronizacao.objects.get().ultimo_transaction_id
        == transaction_id
    )


def test_registrar_nao_afeta_outro_registro() -> None:
    """A sequência é controlada por registro."""
    repositorio = RepositorioControleSincronizacao()

    with transaction.atomic():
        repositorio.travar("tipo_calendario", 10, uuid4())
        repositorio.travar("tipo_calendario", 11, uuid4())
        repositorio.registrar("tipo_calendario", 10, 5, uuid4())

    assert (
        ControleSincronizacao.objects.get(id_registro=11).ultima_sequencia == 0
    )


def test_str_identifica_registro() -> None:
    """O texto do controle mostra tabela e id."""
    controle = ControleSincronizacao(tabela="tipo_calendario", id_registro=7)

    assert str(controle) == "tipo_calendario:7"
