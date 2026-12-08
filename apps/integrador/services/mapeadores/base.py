"""Mapeador do payload da outbox para uma linha do legado."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import MensagemInvalidaError

# Colunas do Microsserviço que não existem nas tabelas do legado.
COLUNAS_IGNORADAS = frozenset({"codigo_uuid"})


@dataclass(frozen=True)
class MapeadorLegado:
    """Converte o payload da outbox em uma linha do legado.

    Por padrão, cada coluna do payload vai para a coluna de mesmo nome no
    legado. Só as diferenças precisam ser informadas.

    Attributes:
        tabela_legado: Tabela de destino no SGP_DB.
        renomear: Coluna do payload → coluna do legado, quando os nomes
            diferem.
        ignorar: Colunas do payload que não vão para o legado, além de
            ``COLUNAS_IGNORADAS``.
    """

    tabela_legado: str
    renomear: Mapping[str, str] = field(default_factory=dict)
    ignorar: frozenset[str] = frozenset()

    def mapear(self, registro: RegistroOutbox) -> dict[str, Any]:
        """Monta as colunas do legado a partir do registro da outbox.

        Args:
            registro: Registro lido da outbox.

        Returns:
            Colunas da linha no formato do legado.

        Raises:
            MensagemInvalidaError: Se faltar no payload uma coluna a
                renomear.
        """
        faltando = sorted(set(self.renomear) - set(registro.payload))
        if faltando:
            raise MensagemInvalidaError(
                f"Payload de {registro.tabela} sem as colunas {faltando}."
            )
        ignoradas = COLUNAS_IGNORADAS | self.ignorar
        linha = {
            self.renomear.get(coluna, coluna): valor
            for coluna, valor in registro.payload.items()
            if coluna not in ignoradas
        }
        linha["id"] = registro.registro_id
        return linha
