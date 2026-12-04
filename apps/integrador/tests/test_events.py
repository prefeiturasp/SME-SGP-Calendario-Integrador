"""Testes da mensagem e do registro da outbox."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from apps.integrador.constants import Acao
from apps.integrador.domain.events import (
    MensagemSincronizacao,
    RegistroOutbox,
)
from apps.integrador.domain.excecoes import MensagemInvalidaError

TRANSACTION_ID = "6f1c2a3e-8b4d-4c5e-9f60-718293a4b5c6"


def _linha_outbox(**alteracoes: Any) -> dict[str, Any]:
    """Monta uma linha válida da outbox com as alterações informadas."""
    linha: dict[str, Any] = {
        "transaction_id": UUID(TRANSACTION_ID),
        "tabela": "tipo_calendario",
        "registro_id": 10,
        "codigo_uuid": uuid4(),
        "acao": "ALTERAR",
        "sequencia": 3,
        "versao_payload": 1,
        "payload": {"id": 10, "nome": "Calendário 2027"},
        "criado_em": datetime(2026, 12, 3, tzinfo=UTC),
    }
    linha.update(alteracoes)
    return linha


def test_mensagem_de_corpo_valido() -> None:
    """Lê o transaction_id do corpo publicado pelo Microsserviço."""
    mensagem = MensagemSincronizacao.de_corpo(
        {"transaction_id": TRANSACTION_ID}
    )

    assert mensagem.transaction_id == UUID(TRANSACTION_ID)


@pytest.mark.parametrize(
    "corpo",
    [
        None,
        "texto",
        [TRANSACTION_ID],
        {},
        {"transaction_id": None},
        {"transaction_id": 123},
        {"transaction_id": "nao-e-uuid"},
    ],
)
def test_mensagem_de_corpo_invalido(corpo: object) -> None:
    """Rejeita corpo fora do contrato."""
    with pytest.raises(MensagemInvalidaError):
        MensagemSincronizacao.de_corpo(corpo)


def test_registro_de_dict_valido() -> None:
    """Converte a linha da outbox em registro do domínio."""
    registro = RegistroOutbox.de_dict(_linha_outbox())

    assert registro.transaction_id == UUID(TRANSACTION_ID)
    assert registro.acao is Acao.ALTERAR
    assert registro.sequencia == 3


def test_registro_aceita_uuid_em_texto() -> None:
    """Aceita UUIDs em texto, como vêm de SQL cru."""
    registro = RegistroOutbox.de_dict(
        _linha_outbox(transaction_id=TRANSACTION_ID)
    )

    assert registro.transaction_id == UUID(TRANSACTION_ID)


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"tabela": ""},
        {"acao": "REMOVER"},
        {"sequencia": 0},
        {"sequencia": -1},
        {"versao_payload": 2},
        {"payload": ["lista"]},
        {"codigo_uuid": "nao-e-uuid"},
        {"registro_id": "abc"},
    ],
)
def test_registro_de_dict_invalido(alteracoes: dict[str, Any]) -> None:
    """Rejeita linha da outbox fora do contrato."""
    with pytest.raises(MensagemInvalidaError):
        RegistroOutbox.de_dict(_linha_outbox(**alteracoes))


def test_registro_sem_coluna() -> None:
    """Rejeita linha da outbox sem coluna obrigatória."""
    linha = _linha_outbox()
    del linha["sequencia"]

    with pytest.raises(MensagemInvalidaError):
        RegistroOutbox.de_dict(linha)


def test_registro_imutavel() -> None:
    """O registro não pode ser alterado depois de criado."""
    registro = RegistroOutbox.de_dict(_linha_outbox())

    with pytest.raises(AttributeError):
        registro.sequencia = 4  # type: ignore[misc]
