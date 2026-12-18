"""Mapeadores das tabelas da outbox para o legado."""

from apps.integrador.services.mapeadores.base import MapeadorLegado

MAPEADORES: dict[str, MapeadorLegado] = {
    "tipo_calendario": MapeadorLegado(
        "tipo_calendario", renomear={"modalidade_id": "modalidade"}
    ),
    "fechamento_reabertura_bimestre": MapeadorLegado(
        "fechamento_reabertura_bimestre",
        renomear={"reabertura_id": "fechamento_reabertura_id"},
    ),
}


def obter_mapeador(tabela: str) -> MapeadorLegado:
    """Devolve o mapeador da tabela da outbox.

    Args:
        tabela: Tabela informada na outbox.

    Returns:
        Mapeador com os ajustes da tabela ou, sem ajustes, o que copia as
        colunas para a tabela de mesmo nome no legado.
    """
    return MAPEADORES.get(tabela) or MapeadorLegado(tabela)
