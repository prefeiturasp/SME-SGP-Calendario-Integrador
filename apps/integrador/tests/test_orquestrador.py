"""Testes do orquestrador da sincronização."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from django.db import OperationalError

from apps.integrador.constants import Decisao
from apps.integrador.domain.excecoes import (
    IdentidadeRegistroError,
    LacunaSequenciaError,
    MensagemInvalidaError,
    OutboxNaoEncontradaError,
)
from apps.integrador.persistence.models import ControleSincronizacao
from apps.integrador.persistence.repositorio_legado import (
    RepositorioLegadoSimulado,
)
from apps.integrador.services.orquestrador import OrquestradorSincronizacao
from apps.integrador.tests.dados import CODIGO_UUID, OutboxEmMemoria

pytestmark = pytest.mark.django_db


class LegadoIndisponivel(RepositorioLegadoSimulado):
    """Legado que falha como um banco fora do ar."""

    def inserir_ou_atualizar(
        self,
        tabela: str,
        dados: dict[str, Any],
        referencias: dict[str, UUID | None],
    ) -> None:
        """Simula a queda do SGP_DB."""
        raise OperationalError("SGP_DB indisponível")


@pytest.fixture
def outbox() -> OutboxEmMemoria:
    """Outbox em memória."""
    return OutboxEmMemoria()


@pytest.fixture
def legado() -> RepositorioLegadoSimulado:
    """Legado simulado."""
    return RepositorioLegadoSimulado()


@pytest.fixture
def orquestrador(
    outbox: OutboxEmMemoria, legado: RepositorioLegadoSimulado
) -> OrquestradorSincronizacao:
    """Orquestrador com outbox em memória e legado simulado."""
    return OrquestradorSincronizacao(
        repositorio_outbox=outbox,
        repositorio_legado=legado,
    )


def _corpo(transaction_id: UUID) -> dict[str, str]:
    """Corpo da mensagem publicada pelo Microsserviço."""
    return {"transaction_id": str(transaction_id)}


def _ultima_sequencia() -> int:
    """Última sequência aplicada no registro 10."""
    return ControleSincronizacao.objects.get(id_registro=10).ultima_sequencia


def test_aplica_primeira_sequencia(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Grava no legado e registra a sequência."""
    transaction_id = outbox.adicionar(acao="INSERIR")

    decisao = orquestrador.processar(_corpo(transaction_id))

    assert decisao is Decisao.APLICAR
    assert legado.gravacoes[0]["operacao"] == "inserir_ou_atualizar"
    assert legado.gravacoes[0]["dados"]["modalidade"] == 1
    assert _ultima_sequencia() == 1
    assert (
        ControleSincronizacao.objects.get().ultimo_transaction_id
        == transaction_id
    )


def test_excluir(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """A ação EXCLUIR vira exclusão no legado."""
    transaction_id = outbox.adicionar(acao="EXCLUIR")

    orquestrador.processar(_corpo(transaction_id))

    assert list(legado.gravacoes) == [
        {
            "operacao": "excluir",
            "tabela": "tipo_calendario",
            "codigo_uuid": CODIGO_UUID,
            "auditoria": {
                "alterado_em": None,
                "alterado_por": None,
                "alterado_rf": None,
            },
        }
    ]


def test_descarta_sequencia_ja_aplicada(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """A mesma mensagem duas vezes grava uma vez só."""
    transaction_id = outbox.adicionar()
    orquestrador.processar(_corpo(transaction_id))

    decisao = orquestrador.processar(_corpo(transaction_id))

    assert decisao is Decisao.DESCARTAR
    assert len(legado.gravacoes) == 1
    assert _ultima_sequencia() == 1


def test_adia_lacuna_sem_gravar(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Sequência 2 antes da 1 não grava e pede nova tentativa."""
    transaction_id = outbox.adicionar(sequencia=2)

    with pytest.raises(LacunaSequenciaError):
        orquestrador.processar(_corpo(transaction_id))

    assert not legado.gravacoes
    assert not ControleSincronizacao.objects.exists()


def test_outbox_nao_encontrada(
    orquestrador: OrquestradorSincronizacao,
) -> None:
    """transaction_id fora da outbox é erro transitório."""
    with pytest.raises(OutboxNaoEncontradaError):
        orquestrador.processar(_corpo(uuid4()))


def test_corpo_invalido(orquestrador: OrquestradorSincronizacao) -> None:
    """Corpo fora do contrato é erro permanente."""
    with pytest.raises(MensagemInvalidaError):
        orquestrador.processar({"id": 1})


def test_tabela_sem_ajuste(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Tabela sem ajuste é gravada na tabela de mesmo nome do legado."""
    transaction_id = outbox.adicionar(
        tabela="feriado_calendario", payload={"id": 10, "nome": "Natal"}
    )

    assert orquestrador.processar(_corpo(transaction_id)) is Decisao.APLICAR
    assert legado.gravacoes[-1]["tabela"] == "feriado_calendario"
    assert legado.gravacoes[-1]["dados"] == {
        "nome": "Natal",
        "codigo_uuid": CODIGO_UUID,
    }


def test_codigo_uuid_divergente(
    orquestrador: OrquestradorSincronizacao,
    outbox: OutboxEmMemoria,
    legado: RepositorioLegadoSimulado,
) -> None:
    """Mesmo registro com outro codigo_uuid não é aplicado."""
    orquestrador.processar(_corpo(outbox.adicionar()))
    transaction_id = outbox.adicionar(sequencia=2, codigo_uuid=uuid4())

    with pytest.raises(IdentidadeRegistroError):
        orquestrador.processar(_corpo(transaction_id))

    assert len(legado.gravacoes) == 1
    assert _ultima_sequencia() == 1


def test_falha_do_banco_desfaz_controle(outbox: OutboxEmMemoria) -> None:
    """Se a gravação no legado falha, a sequência não é registrada."""
    orquestrador = OrquestradorSincronizacao(
        repositorio_outbox=outbox,
        repositorio_legado=LegadoIndisponivel(),
    )
    transaction_id = outbox.adicionar()

    with pytest.raises(OperationalError):
        orquestrador.processar(_corpo(transaction_id))

    assert not ControleSincronizacao.objects.exists()


def test_usa_repositorios_padrao() -> None:
    """Sem parâmetros, usa a outbox real e o legado simulado."""
    orquestrador = OrquestradorSincronizacao()

    assert isinstance(
        orquestrador.repositorio_legado, RepositorioLegadoSimulado
    )
