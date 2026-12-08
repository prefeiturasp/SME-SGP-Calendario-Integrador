"""Testes dos mapeadores para o legado."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from apps.integrador.constants import Acao
from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import MensagemInvalidaError
from apps.integrador.services.mapeadores import obter_mapeador
from apps.integrador.services.mapeadores.base import MapeadorLegado
from apps.integrador.tests.dados import PAYLOAD_TIPO_CALENDARIO


def _registro(
    payload: dict[str, Any], tabela: str = "tipo_calendario"
) -> RegistroOutbox:
    """Monta um registro da outbox com o payload informado."""
    return RegistroOutbox(
        transaction_id=uuid4(),
        tabela=tabela,
        registro_id=10,
        codigo_uuid=uuid4(),
        acao=Acao.ALTERAR,
        sequencia=1,
        versao_payload=1,
        payload=payload,
        criado_em=datetime(2026, 12, 4, tzinfo=UTC),
    )


def test_tipo_calendario_mapeia_colunas_do_legado() -> None:
    """Renomeia a modalidade e descarta o codigo_uuid."""
    linha = obter_mapeador("tipo_calendario").mapear(
        _registro(PAYLOAD_TIPO_CALENDARIO)
    )

    assert linha["id"] == 10
    assert linha["modalidade"] == 1
    assert linha["nome"] == "Calendário 2027"
    assert "modalidade_id" not in linha
    assert "codigo_uuid" not in linha


def test_tipo_calendario_sem_coluna_renomeada() -> None:
    """Payload sem a coluna a renomear é erro permanente."""
    payload = dict(PAYLOAD_TIPO_CALENDARIO)
    del payload["modalidade_id"]

    with pytest.raises(MensagemInvalidaError, match="modalidade_id"):
        obter_mapeador("tipo_calendario").mapear(_registro(payload))


def test_tabela_sem_ajuste_copia_as_colunas() -> None:
    """Sem ajuste, cada coluna vai para a de mesmo nome no legado."""
    payload = {
        "id": 10,
        "nome": "Natal",
        "tipo_calendario_id": 3,
        "codigo_uuid": str(uuid4()),
    }

    mapeador = obter_mapeador("evento")
    linha = mapeador.mapear(_registro(payload, tabela="evento"))

    assert mapeador.tabela_legado == "evento"
    assert linha == {"id": 10, "nome": "Natal", "tipo_calendario_id": 3}


def test_ignora_colunas_informadas() -> None:
    """Colunas em ``ignorar`` não vão para o legado."""
    mapeador = MapeadorLegado("evento", ignorar=frozenset({"nome"}))

    linha = mapeador.mapear(_registro({"nome": "Natal"}, tabela="evento"))

    assert linha == {"id": 10}
