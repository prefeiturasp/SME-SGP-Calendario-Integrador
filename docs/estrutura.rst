Estrutura do projeto
====================

.. code-block:: text

   apps/
     core/                  Health check e utilidades compartilhadas
       api/                 Views e rotas HTTP
       tests/               Testes do app
     integrador/            Sincronização do Calendário com o SGP_DB
       constants.py         Ações da outbox e decisões da política
       domain/              Regras sem Django
         events.py          Mensagem do RabbitMQ e registro da outbox
         policies.py        Aplicar, descartar ou adiar
         excecoes.py        Erros permanentes e transitórios
       services/            Orquestração
         orquestrador.py    Aplica um registro da outbox no legado
         retentativas.py    Decide entre retry e fila de falhas
         mapeadores/        Conversão do payload para as tabelas do legado
       consumers/           Mensageria
         topologia.py       Exchanges e filas do RabbitMQ
         consumidor.py      Bootstep do worker: ack, retry e falhas
       persistence/         Único acesso a banco
         models.py          ControleSincronizacao
         repository.py      Última sequência aplicada por registro
         repositorio_outbox.py  Leitura da outbox no SGP_CALENDARIO_DB
         repositorio_legado.py  Gravação no legado
         estrutura_legado.py  Colunas e chaves das tabelas do legado
         regras_legado.py   Exceções ao padrão de gravação no legado
         queries.py         SQL da outbox e do legado
       migrations/          Tabela de controle no schema do integrador
       tests/               Testes do app
   config/
     settings.py            Configuração lida do ambiente
     celery.py              Aplicação Celery e registro do consumidor
     routers.py             Roteamento entre os bancos
     urls.py                Rotas: health, schema e Swagger
   docs/                    Esta documentação
   requirements/
     base.txt               Dependências de produção
     local.txt              Ferramentas de desenvolvimento
   scripts/                 Pre-commit, testes no Docker, bancos de dev e migrations
   testes/                  Testes E2E

Componentes da sincronização
----------------------------

Cada componente do diagrama C3 do worker de sincronização, no Portal de
Arquitetura, tem um módulo correspondente:

.. list-table::
   :header-rows: 1

   * - Componente
     - Módulo
     - Responsabilidade
   * - EventConsumer
     - ``consumers/consumidor.py``
     - Recebe a mensagem do RabbitMQ e decide ack, retry ou DLQ
   * - SynchOrchestrator
     - ``services/orquestrador.py``
     - Lê a outbox, trava o registro, aplica a política e grava
   * - LegacyMapper
     - ``services/mapeadores/``
     - Converte o payload da outbox para as colunas do legado
   * - RetryManager
     - ``services/retentativas.py``
     - Classifica o erro e conta as tentativas
   * - LegacyRepository
     - ``persistence/repositorio_legado.py``
     - Grava no SGP_DB pelo ``codigo_uuid``, ou só simula, conforme
       ``MODO_GRAVACAO_LEGADO``

Fluxo de uma mensagem
---------------------

#. O Microsserviço grava a alteração e o registro da ``outbox`` na mesma
   transação e publica só o ``transaction_id`` no RabbitMQ.
#. O consumidor recebe a mensagem da fila principal, uma por vez.
#. O orquestrador lê o registro na ``outbox`` do ``SGP_CALENDARIO_DB``,
   pelo ``transaction_id``.
#. Numa transação do ``SGP_DB``, o orquestrador trava o controle do
   registro (``SELECT ... FOR UPDATE``) e compara a sequência recebida com
   a última aplicada:

   - próxima sequência: grava no legado e registra a sequência;
   - sequência já aplicada ou antiga: descarta;
   - sequência adiantada (lacuna): adia.

#. Depois do commit, o consumidor dá ``ack``. Se a mensagem foi adiada ou
   houve falha transitória, ela vai para a fila de retry e volta à fila
   principal após a espera. Se a mensagem é inválida ou as tentativas
   acabaram, vai para a fila de falhas (DLQ).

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
     - Escrita; recebe as migrations, só no schema do integrador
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
