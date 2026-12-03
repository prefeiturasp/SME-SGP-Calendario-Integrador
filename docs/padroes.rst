Padrões adotados
================

O projeto segue o guia de padrões Python + Django da SME.

Código
------

- Código, rotas, logs e documentação em pt-br.
- Apps em ``apps/``; configuração em ``config/``.
- Camadas: ``api/views.py`` → services → repository → models. Só a
  persistência acessa o banco.
- Docstrings no padrão Google em todas as classes e funções públicas.
- Tipagem obrigatória: mypy com ``disallow_untyped_defs``.

Qualidade
---------

.. list-table::
   :header-rows: 1

   * - Ferramenta
     - Uso
   * - black
     - Formatação, com 79 colunas
   * - ruff
     - Lint, ordenação de imports e docstrings
   * - mypy
     - Tipagem estática, com os plugins de Django e DRF
   * - pytest e coverage
     - Testes, com cobertura mínima de 80%
   * - pre-commit
     - Roda black, ruff e mypy a cada commit

Testes
------

- Testes unitários em ``apps/<app>/tests/``; testes E2E em ``testes/``.
- SQLite em memória durante os testes.

Configuração
------------

- Todo valor que muda entre ambientes vem de variável de ambiente.
- O ``.env`` nunca é commitado; o ``.env.example`` tem só placeholders.
- Sem Django Admin.
