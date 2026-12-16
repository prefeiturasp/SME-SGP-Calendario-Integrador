"""SQL da leitura da outbox e da gravação no legado."""

from collections.abc import Sequence

from psycopg import sql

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


def montar_upsert(
    schema: str, tabela: str, colunas: Sequence[str]
) -> sql.Composed:
    """Monta o upsert de uma linha do legado pelo ``codigo_uuid``.

    Args:
        schema: Schema das tabelas do legado.
        tabela: Tabela do legado.
        colunas: Colunas gravadas, na ordem dos parâmetros. Inclui
            ``codigo_uuid``.

    Returns:
        Comando com um parâmetro por coluna.
    """
    return sql.SQL(
        "INSERT INTO {tabela} ({colunas}) VALUES ({valores}) "
        "ON CONFLICT (codigo_uuid) DO UPDATE SET {atribuicoes}"
    ).format(
        tabela=sql.Identifier(schema, tabela),
        colunas=sql.SQL(", ").join(map(sql.Identifier, colunas)),
        valores=sql.SQL(", ").join(sql.Placeholder() * len(colunas)),
        atribuicoes=sql.SQL(", ").join(
            sql.SQL("{coluna} = EXCLUDED.{coluna}").format(
                coluna=sql.Identifier(coluna)
            )
            for coluna in colunas
            if coluna != "codigo_uuid"
        ),
    )


def montar_exclusao_logica(
    schema: str, tabela: str, colunas: Sequence[str]
) -> sql.Composed:
    """Monta a exclusão lógica de uma linha do legado.

    Args:
        schema: Schema das tabelas do legado.
        tabela: Tabela do legado.
        colunas: Colunas de auditoria gravadas junto com ``excluido``.

    Returns:
        Comando com um parâmetro por coluna e, no fim, o ``codigo_uuid``.
    """
    atribuicoes = [sql.Composed([sql.SQL("excluido = true")])] + [
        sql.SQL("{} = {}").format(sql.Identifier(coluna), sql.Placeholder())
        for coluna in colunas
    ]
    return sql.SQL(
        "UPDATE {tabela} SET {atribuicoes} WHERE codigo_uuid = {codigo_uuid}"
    ).format(
        tabela=sql.Identifier(schema, tabela),
        atribuicoes=sql.SQL(", ").join(atribuicoes),
        codigo_uuid=sql.Placeholder(),
    )
