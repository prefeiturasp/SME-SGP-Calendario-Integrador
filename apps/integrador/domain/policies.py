"""Política de ordem e idempotência da sincronização."""

from apps.integrador.constants import Decisao


class PoliticaSincronizacao:
    """Decide o destino de uma alteração pela sequência do registro."""

    @staticmethod
    def decidir(ultima_sequencia: int, sequencia: int) -> Decisao:
        """Compara a sequência recebida com a última aplicada.

        Args:
            ultima_sequencia: Última sequência aplicada no registro; ``0``
                quando nenhuma foi aplicada.
            sequencia: Sequência da alteração recebida.

        Returns:
            ``APLICAR`` se for a próxima; ``DESCARTAR`` se já foi aplicada
            ou é antiga; ``ADIAR`` se houver lacuna.
        """
        proxima = ultima_sequencia + 1
        if sequencia < proxima:
            return Decisao.DESCARTAR
        if sequencia == proxima:
            return Decisao.APLICAR
        return Decisao.ADIAR
