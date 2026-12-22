"""Regras da gravação que dependem de como o legado (SGP_DB) é modelado.

Tudo o que foge do padrão "coluna do payload → coluna de mesmo nome, chave
estrangeira traduzida pelo ``<campo>_codigo_uuid``" fica aqui.

Attributes:
    COLUNAS_OPCIONAIS: Colunas de auditoria e ``excluido``, descartadas
        quando a tabela do legado não as tem. A falta de qualquer outra
        coluna é erro permanente.
    COLUNAS_REPASSADAS: Chaves estrangeiras gravadas com o valor do
        payload, sem tradução.
    COLUNA_CODIGO_EOL: Tabela apontada → coluna com o código EOL. A chave
        que aponta para essas tabelas vem com o código no payload e é
        gravada com o id que tem esse código no legado.
    REFERENCIAS_SEM_CONSTRAINT: Tabela → coluna → tabela apontada, para as
        chaves estrangeiras que o legado usa sem constraint e que, por
        isso, não aparecem no catálogo.
"""

COLUNAS_OPCIONAIS = frozenset(
    {
        "criado_em",
        "criado_por",
        "criado_rf",
        "alterado_em",
        "alterado_por",
        "alterado_rf",
        "excluido",
    }
)

COLUNAS_REPASSADAS = frozenset({"wf_aprovacao_id", "aprovador_id"})

COLUNA_CODIGO_EOL = {"dre": "dre_id", "ue": "ue_id"}

REFERENCIAS_SEM_CONSTRAINT: dict[str, dict[str, str]] = {
    "evento": {"tipo_evento_id": "evento_tipo"},
    "periodo_escolar": {"tipo_calendario_id": "tipo_calendario"},
}
