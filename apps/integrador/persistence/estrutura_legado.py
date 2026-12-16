"""Estrutura das tabelas do legado, lida do catálogo do SGP_DB."""

from dataclasses import dataclass

from django.conf import settings
from django.db import connections

from apps.integrador.domain.excecoes import EstruturaLegadoError
from apps.integrador.persistence.queries import OBTER_ESTRUTURA_TABELA

REFERENCIAS_SEM_CONSTRAINT: dict[str, dict[str, str]] = {
    "evento": {"tipo_evento_id": "evento_tipo"},
    "periodo_escolar": {"tipo_calendario_id": "tipo_calendario"},
}


@dataclass(frozen=True)
class EstruturaTabela:
    """Colunas e chaves estrangeiras de uma tabela do legado.

    Attributes:
        colunas: Nomes das colunas.
        referencias: Coluna de chave estrangeira → tabela apontada.
    """

    colunas: frozenset[str]
    referencias: dict[str, str]


def obter_estrutura(tabela: str) -> EstruturaTabela:
    """Lê as colunas e as chaves estrangeiras de uma tabela.

    Args:
        tabela: Tabela do legado.

    Returns:
        Estrutura da tabela.

    Raises:
        EstruturaLegadoError: Se a tabela não existir no legado.
    """
    with connections["default"].cursor() as cursor:
        cursor.execute(
            OBTER_ESTRUTURA_TABELA, [settings.SCHEMA_TABELAS_LEGADO, tabela]
        )
        linhas = cursor.fetchall()
    if not linhas:
        raise EstruturaLegadoError(f"Tabela {tabela} não existe no legado.")
    referencias = dict(REFERENCIAS_SEM_CONSTRAINT.get(tabela, {}))
    referencias.update(
        {coluna: apontada for coluna, apontada in linhas if apontada}
    )
    return EstruturaTabela(
        colunas=frozenset(coluna for coluna, _ in linhas),
        referencias=referencias,
    )
