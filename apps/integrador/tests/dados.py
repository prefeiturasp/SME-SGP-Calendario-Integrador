"""Dados de exemplo usados nos testes do integrador."""

from typing import Any

# Linha de tipo_calendario do Microsserviço, como vai no payload da outbox.
PAYLOAD_TIPO_CALENDARIO: dict[str, Any] = {
    "id": 10,
    "ano_letivo": 2027,
    "nome": "Calendário 2027",
    "situacao": True,
    "migrado": False,
    "semestre": None,
    "id_modalidade": 1,
    "periodo": 1,
    "excluido": False,
    "codigo_uuid": "0b7e3c1a-2f4d-4e5b-8c6d-7e8f9a0b1c2d",
    "criado_em": "2026-12-04T10:00:00-03:00",
    "criado_por": "Sistema",
    "criado_rf": "0",
    "alterado_em": None,
    "alterado_por": None,
    "alterado_rf": None,
}
