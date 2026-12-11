"""Fixtures compartilhadas pelos testes do integrador."""

from collections.abc import Iterator
from typing import Any

import pytest
from kombu import Connection
from kombu.common import maybe_declare  # type: ignore[import-not-found]

from apps.integrador.consumers import consumidor
from apps.integrador.consumers.topologia import Topologia, criar_topologia


@pytest.fixture(autouse=True)
def fechamentos(monkeypatch: pytest.MonkeyPatch) -> list[None]:
    """Conta as chamadas a ``close_old_connections`` sem tocar no banco.

    Fechar a conexão no meio de um teste desfaria a transação que isola
    o teste.
    """
    chamadas: list[None] = []
    monkeypatch.setattr(
        consumidor, "close_old_connections", lambda: chamadas.append(None)
    )
    return chamadas


@pytest.fixture
def topologia() -> Topologia:
    """Topologia padrão."""
    return criar_topologia()


@pytest.fixture
def canal(topologia: Topologia) -> Iterator[Any]:
    """Canal em memória com a topologia declarada e limpa no fim."""
    with Connection("memory://") as conexao:
        canal: Any = conexao.channel()
        filas = (topologia.fila, topologia.fila_erros, topologia.fila_retry)
        for fila in filas:
            maybe_declare(fila, canal)
        yield canal
        for fila in filas:
            canal.queue_purge(fila.name)
