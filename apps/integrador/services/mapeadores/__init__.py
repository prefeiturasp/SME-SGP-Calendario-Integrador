"""Registro dos mapeadores por tabela da outbox."""

from apps.integrador.domain.excecoes import TabelaSemMapeadorError
from apps.integrador.services.mapeadores.base import MapeadorLegado
from apps.integrador.services.mapeadores.tipo_calendario import (
    MapeadorTipoCalendario,
)

MAPEADORES: dict[str, MapeadorLegado] = {
    "tipo_calendario": MapeadorTipoCalendario(),
}


def obter_mapeador(tabela: str) -> MapeadorLegado:
    """Devolve o mapeador da tabela da outbox.

    Args:
        tabela: Tabela informada na outbox.

    Returns:
        Mapeador da tabela.

    Raises:
        TabelaSemMapeadorError: Se a tabela não tiver mapeador.
    """
    try:
        return MAPEADORES[tabela]
    except KeyError as erro:
        raise TabelaSemMapeadorError(
            f"Tabela {tabela} sem mapeador para o legado."
        ) from erro
