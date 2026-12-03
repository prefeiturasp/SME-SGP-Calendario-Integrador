Estrutura do projeto
====================

.. code-block:: text

   apps/
     core/              Health check e utilidades compartilhadas
       api/             Views e rotas HTTP
       tests/           Testes do app
   config/
     settings.py        Configuração lida do ambiente
     celery.py          Aplicação Celery do worker
     routers.py         Roteamento entre os bancos
     urls.py            Rotas: health, schema e Swagger
   docs/                Esta documentação
   requirements/
     base.txt           Dependências de produção
     local.txt          Ferramentas de desenvolvimento
   scripts/             Pre-commit, testes no Docker e bancos de dev
   testes/              Testes E2E

Processos
---------

A mesma imagem roda dois processos:

.. list-table::
   :header-rows: 1

   * - Processo
     - Comando
     - Responsabilidade
   * - ``web``
     - gunicorn
     - Health check e documentação da API
   * - ``worker``
     - ``celery -A config worker``
     - Consumo das mensagens do RabbitMQ

Bancos de dados
---------------

.. list-table::
   :header-rows: 1

   * - Alias
     - Banco
     - Acesso
   * - ``default``
     - ``SGP_DB`` (legado), schema ``integrador_calendario``
     - Escrita só no schema do integrador; recebe as migrations
   * - ``calendario``
     - ``SGP_CALENDARIO_DB``, schema ``calendario``
     - Somente leitura; nunca recebe migrations

O ``RoteadorBancos`` (``config/routers.py``) só permite migrations no
``default``.

API HTTP
--------

O projeto não expõe endpoints de negócio. A permissão padrão do DRF bloqueia
qualquer rota nova; apenas o health, o schema e o Swagger liberam o acesso
na própria view.

.. list-table::
   :header-rows: 1

   * - Rota
     - Descrição
   * - ``GET /api/v1/health/``
     - Retorna ``{"status": "ok"}`` para liveness e readiness
   * - ``GET /api/v1/schema/``
     - Schema OpenAPI 3
   * - ``GET /api/v1/docs/``
     - Swagger UI
