"""Mapeador do payload da outbox para uma linha do legado."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from apps.integrador.domain.events import RegistroOutbox
from apps.integrador.domain.excecoes import MensagemInvalidaError

COLUNAS_IGNORADAS = frozenset({"id"})
COLUNAS_AUDITORIA = ("alterado_em", "alterado_por", "alterado_rf")

SUFIXO_REFERENCIA = "_codigo_uuid"
CAMPOS_REPASSADOS = frozenset({"modalidade", "dre", "ue"})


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
        ``codigo_uuid`` liga os dois registros. As chaves estrangeiras
        também não: saem em ``mapear_referencias``.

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
        ignoradas = (
            COLUNAS_IGNORADAS
            | self.ignorar
            | {f"{campo}_id" for campo in self._campos_referencia(registro)}
        )
        linha = {
            self.renomear.get(coluna, coluna): valor
            for coluna, valor in registro.payload.items()
            if coluna not in ignoradas
            and not coluna.endswith(SUFIXO_REFERENCIA)
        }
        linha["codigo_uuid"] = registro.codigo_uuid
        return linha

    def mapear_referencias(
        self, registro: RegistroOutbox
    ) -> dict[str, UUID | None]:
        """Separa as chaves estrangeiras, identificadas por ``codigo_uuid``.

        Args:
            registro: Registro lido da outbox.

        Returns:
            Coluna do legado → ``codigo_uuid`` do registro apontado, ou
            ``None`` se a chave for nula.

        Raises:
            MensagemInvalidaError: Se o ``codigo_uuid`` for inválido ou
                vier nulo com o id preenchido.
        """
        referencias: dict[str, UUID | None] = {}
        for campo in self._campos_referencia(registro):
            coluna = f"{campo}_id"
            valor = registro.payload[f"{campo}{SUFIXO_REFERENCIA}"]
            if valor is None and registro.payload.get(coluna) is not None:
                raise MensagemInvalidaError(
                    f"Payload de {registro.tabela} com {coluna} e sem o "
                    "codigo_uuid."
                )
            try:
                codigo_uuid = None if valor is None else UUID(str(valor))
            except ValueError as erro:
                raise MensagemInvalidaError(
                    f"Payload de {registro.tabela} com codigo_uuid "
                    f"inválido em {coluna}."
                ) from erro
            referencias[self.renomear.get(coluna, coluna)] = codigo_uuid
        return referencias

    @staticmethod
    def _campos_referencia(registro: RegistroOutbox) -> list[str]:
        """Lista os campos do payload que precisam de tradução.

        Args:
            registro: Registro lido da outbox.

        Returns:
            Nomes dos campos, sem sufixo.
        """
        campos = (
            chave.removesuffix(SUFIXO_REFERENCIA)
            for chave in registro.payload
            if chave.endswith(SUFIXO_REFERENCIA)
        )
        return [campo for campo in campos if campo not in CAMPOS_REPASSADOS]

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
