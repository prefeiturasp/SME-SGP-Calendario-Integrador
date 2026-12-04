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


VERSOES_PAYLOAD_SUPORTADAS = frozenset({1})
