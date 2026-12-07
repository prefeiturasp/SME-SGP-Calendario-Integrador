"""Testes dos mapeadores para o legado."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from apps.integrador.constants import Acao
from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import (
    MensagemInvalidaError,
    TabelaSemMapeadorError,
)
from apps.integrador.services.mapeadores import obter_mapeador
from apps.integrador.services.mapeadores.tipo_calendario import (
    MapeadorTipoCalendario,
)
from apps.integrador.tests.dados import PAYLOAD_TIPO_CALENDARIO


def _registro(payload: dict[str, Any]) -> RegistroOutbox:
    """Monta um registro de ``tipo_calendario`` com o payload informado."""
    return RegistroOutbox(
        transaction_id=uuid4(),
        tabela="tipo_calendario",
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
    linha = MapeadorTipoCalendario().mapear(_registro(PAYLOAD_TIPO_CALENDARIO))

    assert linha["id"] == 10
    assert linha["modalidade"] == 1
    assert linha["nome"] == "Calendário 2027"
    assert "id_modalidade" not in linha
    assert "codigo_uuid" not in linha


def test_tipo_calendario_sem_coluna() -> None:
    """Payload sem coluna esperada é erro permanente."""
    payload = dict(PAYLOAD_TIPO_CALENDARIO)
    del payload["nome"]

    with pytest.raises(MensagemInvalidaError, match="nome"):
        MapeadorTipoCalendario().mapear(_registro(payload))


def test_obter_mapeador_por_tabela() -> None:
    """Devolve o mapeador registrado para a tabela."""
    assert isinstance(
        obter_mapeador("tipo_calendario"), MapeadorTipoCalendario
    )


def test_obter_mapeador_tabela_desconhecida() -> None:
    """Tabela sem mapeador é erro permanente."""
    with pytest.raises(TabelaSemMapeadorError):
        obter_mapeador("tabela_inexistente")
