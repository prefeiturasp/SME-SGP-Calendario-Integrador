"""Testes da política de sincronização."""

import pytest

from apps.integrador.constants import Decisao
from apps.integrador.domain.policies import PoliticaSincronizacao


@pytest.mark.parametrize(
    ("ultima_sequencia", "sequencia", "esperado"),
    [
        (0, 1, Decisao.APLICAR),
        (1, 2, Decisao.APLICAR),
        (41, 42, Decisao.APLICAR),
        (1, 1, Decisao.DESCARTAR),
        (2, 1, Decisao.DESCARTAR),
        (5, 3, Decisao.DESCARTAR),
        (0, 2, Decisao.ADIAR),
        (1, 3, Decisao.ADIAR),
        (5, 9, Decisao.ADIAR),
    ],
)
def test_decidir(
    ultima_sequencia: int, sequencia: int, esperado: Decisao
) -> None:
    """Aplica a próxima, descarta repetida ou antiga e adia lacuna."""
    assert (
        PoliticaSincronizacao.decidir(ultima_sequencia, sequencia) == esperado
    )
