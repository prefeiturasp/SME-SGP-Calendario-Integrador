"""SQL usado na leitura da outbox do SGP_CALENDARIO_DB."""

COLUNAS_OUTBOX = (
    "transaction_id",
    "tabela",
    "registro_id",
    "codigo_uuid",
    "acao",
    "sequencia",
    "versao_payload",
    "payload",
    "criado_em",
)

OBTER_OUTBOX_POR_TRANSACTION_ID = (
    f"SELECT {', '.join(COLUNAS_OUTBOX)} "
    "FROM outbox WHERE transaction_id = %s"
)
