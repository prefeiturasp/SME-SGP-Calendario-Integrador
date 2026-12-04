"""Exceções do domínio de sincronização."""


class MensagemInvalidaError(ValueError):
    """Mensagem ou registro da outbox fora do contrato combinado."""
