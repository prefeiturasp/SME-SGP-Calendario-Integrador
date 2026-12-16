"""Exceções do domínio de sincronização."""


class MensagemInvalidaError(ValueError):
    """Mensagem ou registro da outbox fora do contrato combinado.

    Erro permanente: repetir não resolve.
    """


class IdentidadeRegistroError(MensagemInvalidaError):
    """``codigo_uuid`` diferente do já registrado para o mesmo registro."""


class EstruturaLegadoError(MensagemInvalidaError):
    """Tabela, coluna ou referência da outbox sem destino no legado."""


class OutboxNaoEncontradaError(Exception):
    """``transaction_id`` ainda não encontrado na outbox.

    Erro transitório: a mensagem pode ter chegado antes da réplica.
    """


class RegistroLegadoNaoEncontradoError(Exception):
    """Registro a excluir não existe no legado.

    Erro transitório: a carga do registro pode ainda não ter terminado.
    """


class ReferenciaNaoEncontradaError(Exception):
    """Registro apontado por uma chave estrangeira não está no legado.

    Erro transitório: a mensagem dele pode ainda não ter sido aplicada.
    """


class LacunaSequenciaError(Exception):
    """Sequência maior que a próxima esperada; a mensagem deve esperar."""
