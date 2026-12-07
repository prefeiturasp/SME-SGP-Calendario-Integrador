"""Contrato e base dos mapeadores para o legado."""

from typing import Any, Protocol

from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import MensagemInvalidaError


class MapeadorLegado(Protocol):
    """Converte o payload da outbox em uma linha do legado.

    Attributes:
        tabela_legado: Tabela de destino no SGP_DB.
    """

    tabela_legado: str

    def mapear(self, registro: RegistroOutbox) -> dict[str, Any]:
        """Monta as colunas do legado a partir do registro da outbox.

        Args:
            registro: Registro lido da outbox.

        Returns:
            Colunas da linha no formato do legado.
        """
        ...


class MapeadorPorColunas:
    """Mapeador que renomeia colunas do payload para o legado.

    Attributes:
        tabela_legado: Tabela de destino no SGP_DB.
        colunas: Coluna do payload → coluna do legado. Colunas do payload
            fora deste dicionário são ignoradas.
    """

    tabela_legado: str
    colunas: dict[str, str]

    def mapear(self, registro: RegistroOutbox) -> dict[str, Any]:
        """Monta as colunas do legado a partir do registro da outbox.

        Args:
            registro: Registro lido da outbox.

        Returns:
            Colunas da linha no formato do legado.

        Raises:
            MensagemInvalidaError: Se faltar coluna no payload.
        """
        faltando = sorted(set(self.colunas) - set(registro.payload))
        if faltando:
            raise MensagemInvalidaError(
                f"Payload de {registro.tabela} sem as colunas {faltando}."
            )
        linha = {
            destino: registro.payload[origem]
            for origem, destino in self.colunas.items()
        }
        linha["id"] = registro.registro_id
        return linha
