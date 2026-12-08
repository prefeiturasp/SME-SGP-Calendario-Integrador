"""Mapeadores das tabelas da outbox para o legado."""

from apps.integrador.services.mapeadores.base import MapeadorLegado

# Só as tabelas cujas colunas diferem do legado. As demais são copiadas
# coluna a coluna, com o mesmo nome.
MAPEADORES: dict[str, MapeadorLegado] = {
    "tipo_calendario": MapeadorLegado(
        "tipo_calendario", renomear={"modalidade_id": "modalidade"}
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
