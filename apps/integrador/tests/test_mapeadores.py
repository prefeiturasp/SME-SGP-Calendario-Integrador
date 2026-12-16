"""Testes dos mapeadores para o legado."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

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
    """Renomeia a modalidade, descarta o id e mantém o codigo_uuid."""
    registro = _registro(PAYLOAD_TIPO_CALENDARIO)

    linha = obter_mapeador("tipo_calendario").mapear(registro)

    assert linha["codigo_uuid"] == registro.codigo_uuid
    assert linha["modalidade"] == 1
    assert linha["nome"] == "Calendário 2027"
    assert "modalidade_id" not in linha
    assert "id" not in linha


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
    registro = _registro(payload, tabela="evento")
    linha = mapeador.mapear(registro)

    assert mapeador.tabela_legado == "evento"
    assert linha == {
        "nome": "Natal",
        "tipo_calendario_id": 3,
        "codigo_uuid": registro.codigo_uuid,
    }


def test_ignora_colunas_informadas() -> None:
    """Colunas em ``ignorar`` não vão para o legado."""
    mapeador = MapeadorLegado("evento", ignorar=frozenset({"nome"}))

    registro = _registro({"nome": "Natal"}, tabela="evento")

    assert mapeador.mapear(registro) == {"codigo_uuid": registro.codigo_uuid}


def test_referencias_saem_pelo_codigo_uuid() -> None:
    """O id do Microsserviço não vai para a linha; o uuid é separado."""
    codigo_uuid = uuid4()
    registro = _registro(
        {
            "tipo_calendario_id": 3,
            "tipo_calendario_codigo_uuid": str(codigo_uuid),
            "feriado_id": None,
            "feriado_codigo_uuid": None,
        },
        tabela="evento",
    )
    mapeador = obter_mapeador("evento")

    assert mapeador.mapear(registro) == {"codigo_uuid": registro.codigo_uuid}
    assert mapeador.mapear_referencias(registro) == {
        "tipo_calendario_id": codigo_uuid,
        "feriado_id": None,
    }


def test_modalidade_dre_e_ue_sao_repassadas() -> None:
    """Vão com o valor do payload e sem a chave ``_codigo_uuid``."""
    payload = {
        "modalidade_id": 1,
        "modalidade_codigo_uuid": str(uuid4()),
        "dre_id": 2,
        "dre_codigo_uuid": str(uuid4()),
        "ue_id": None,
        "ue_codigo_uuid": None,
    }
    registro = _registro(payload)
    mapeador = obter_mapeador("tipo_calendario")

    assert mapeador.mapear(registro) == {
        "modalidade": 1,
        "dre_id": 2,
        "ue_id": None,
        "codigo_uuid": registro.codigo_uuid,
    }
    assert mapeador.mapear_referencias(registro) == {}


def test_referencia_renomeada() -> None:
    """A reabertura do bimestre tem outro nome no legado."""
    codigo_uuid = UUID("7d4a5e0c-1b2c-4d3e-9f80-112233445566")
    registro = _registro(
        {
            "reabertura_id": 5,
            "reabertura_codigo_uuid": str(codigo_uuid),
            "bimestre": 1,
        },
        tabela="fechamento_reabertura_bimestre",
    )
    mapeador = obter_mapeador("fechamento_reabertura_bimestre")

    assert mapeador.mapear(registro) == {
        "bimestre": 1,
        "codigo_uuid": registro.codigo_uuid,
    }
    assert mapeador.mapear_referencias(registro) == {
        "fechamento_reabertura_id": codigo_uuid
    }


@pytest.mark.parametrize("valor", [None, "abc"])
def test_referencia_invalida(valor: str | None) -> None:
    """Sem um uuid válido, a chave não pode ser traduzida."""
    registro = _registro(
        {"tipo_calendario_id": 3, "tipo_calendario_codigo_uuid": valor},
        tabela="evento",
    )

    with pytest.raises(MensagemInvalidaError, match="tipo_calendario_id"):
        obter_mapeador("evento").mapear_referencias(registro)


def test_auditoria_da_exclusao() -> None:
    """Só a data e a autoria vão na exclusão."""
    auditoria = obter_mapeador("evento").mapear_auditoria(
        _registro({"nome": "Natal", "alterado_por": "Maria"})
    )

    assert auditoria == {"alterado_por": "Maria"}
