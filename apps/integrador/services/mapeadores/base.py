"""Mapeador do payload da outbox para uma linha do legado."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import MensagemInvalidaError

COLUNAS_IGNORADAS = frozenset({"id"})
COLUNAS_AUDITORIA = ("alterado_em", "alterado_por", "alterado_rf")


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

        O ``id`` do Microsserviço não vai: o legado gera o próprio, e o
        ``codigo_uuid`` liga os dois registros.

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
        linha["codigo_uuid"] = registro.codigo_uuid
        return linha

    def mapear_auditoria(self, registro: RegistroOutbox) -> dict[str, Any]:
        """Separa a data e a autoria de uma exclusão.

        Args:
            registro: Registro lido da outbox, com a ação ``EXCLUIR``.

        Returns:
            Colunas de auditoria presentes no payload.
        """
        return {
            coluna: registro.payload[coluna]
            for coluna in COLUNAS_AUDITORIA
            if coluna in registro.payload
        }
