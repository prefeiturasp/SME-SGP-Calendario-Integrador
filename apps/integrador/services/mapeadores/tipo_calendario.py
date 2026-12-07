"""Mapeador da tabela ``tipo_calendario``."""

from apps.integrador.services.mapeadores.base import MapeadorPorColunas


class MapeadorTipoCalendario(MapeadorPorColunas):
    """Converte ``tipo_calendario`` do Calendário para o legado."""

    tabela_legado = "tipo_calendario"
    colunas = {
        "ano_letivo": "ano_letivo",
        "nome": "nome",
        "situacao": "situacao",
        "migrado": "migrado",
        "semestre": "semestre",
        "id_modalidade": "modalidade",
        "periodo": "periodo",
        "excluido": "excluido",
        "criado_em": "criado_em",
        "criado_por": "criado_por",
        "criado_rf": "criado_rf",
        "alterado_em": "alterado_em",
        "alterado_por": "alterado_por",
        "alterado_rf": "alterado_rf",
    }
