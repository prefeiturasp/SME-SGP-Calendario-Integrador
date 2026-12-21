"""Constantes da sincronização com o SGP_DB."""

from enum import StrEnum


class Acao(StrEnum):
    """Ação registrada na outbox para um registro do Calendário."""

    INSERIR = "INSERIR"
    ALTERAR = "ALTERAR"
    EXCLUIR = "EXCLUIR"


class Decisao(StrEnum):
    """Decisão da política de sincronização para uma mensagem."""

    APLICAR = "APLICAR"
    DESCARTAR = "DESCARTAR"
    ADIAR = "ADIAR"


class ModoGravacao(StrEnum):
    """Como as alterações chegam às tabelas do legado."""

    SIMULADO = "simulado"
    REAL = "real"


VERSOES_PAYLOAD_SUPORTADAS = frozenset({1})
