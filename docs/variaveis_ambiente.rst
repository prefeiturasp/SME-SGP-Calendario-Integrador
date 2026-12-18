Variáveis de ambiente
=====================

O código só lê variáveis de ambiente; nenhum segredo fica no repositório.

.. list-table::
   :header-rows: 1

   * - Ambiente
     - Origem das variáveis
   * - Local
     - ``.env``, criado a partir do ``.env.example`` e lido pelo Docker
       Compose
   * - TEST (QA)
     - Injetadas no pod a partir do gerenciador de segredos corporativo

Aplicação
---------

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``DJANGO_SECRET_KEY``
     - Chave secreta do Django. Sem ela, o servidor não sobe.
   * - ``DJANGO_DEBUG``
     - ``1`` para desenvolvimento, ``0`` para produção.
   * - ``DJANGO_ALLOWED_HOSTS``
     - Hosts aceitos, separados por vírgula.

Logs e tracing
--------------

Lidas pelo SME Sidecar SDK.

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``SME_SERVICE_NAME``, ``SME_SERVICE_VERSION``, ``SME_ENVIRONMENT``
     - Nome, versão e ambiente do serviço nos logs e traces.
   * - ``SME_LOG_LEVEL``
     - Nível do log (``INFO``, ``DEBUG``, ...). Sem ela, o SDK usa
       ``ERROR`` e os logs da sincronização não aparecem.
   * - ``SME_LOG_FORMAT``
     - ``json`` (padrão) ou ``console``.
   * - ``SME_OTEL_ENABLED``
     - ``true`` liga o tracing (padrão ``false``).
   * - ``SME_OTEL_EXPORTER_OTLP_ENDPOINT``,
       ``SME_OTEL_EXPORTER_OTLP_HEADERS``,
       ``SME_OTEL_EXPORTER_OTLP_INSECURE``
     - Collector OTLP, autenticação e uso sem TLS. Fora do ambiente local,
       use ``false`` na última.
   * - ``SME_BROKER_URL``, ``SME_LOG_QUEUE``
     - Broker e fila de logs. Sem a fila, os logs saem só no console.

Bancos de dados
---------------

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``URL_BANCO_SGP_DB``
     - Conexão com o ``SGP_DB``, no formato
       ``postgresql://usuario:senha@host:porta/nome_banco``.
   * - ``SGP_DB_SCHEMA_CONTROLE_SINCRONIZACAO``
     - Schema da tabela ``controle_sincronizacao`` no ``SGP_DB`` (padrão
       ``integrador_calendario``).
   * - ``SGP_DB_SCHEMA_TABELAS_LEGADO``
     - Schema das tabelas do legado no ``SGP_DB`` (padrão ``public``).
   * - ``URL_BANCO_CALENDARIO``
     - Conexão com o ``SGP_CALENDARIO_DB``, no mesmo formato.
   * - ``CALENDARIO_DB_SCHEMA``
     - Schema das tabelas do Calendário no ``SGP_CALENDARIO_DB``, onde fica
       a ``outbox`` (padrão ``calendario``). Deve ser o mesmo usado pelo
       Microsserviço.
   * - ``DB_POOL_MINIMO``, ``DB_POOL_MAXIMO``
     - Conexões mantidas e máximas no pool, por banco e por processo (padrão
       ``1`` e ``4``).
   * - ``DB_TIMEOUT_CONEXAO_SEGUNDOS``
     - Espera por uma conexão (padrão ``10``).
   * - ``DB_TIMEOUT_CONSULTA_SEGUNDOS``
     - Duração máxima de um comando SQL, com a espera por lock (padrão
       ``30``).
   * - ``MODO_GRAVACAO_LEGADO``
     - ``simulado`` (padrão) só registra em log; ``real`` grava nas tabelas
       do legado.

Caracteres especiais no usuário ou na senha vão codificados na URL (``@``
vira ``%40``). Sem ``URL_BANCO_SGP_DB`` ou ``URL_BANCO_CALENDARIO``, o
banco correspondente cai para SQLite em memória.

Mensageria
----------

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``CELERY_BROKER_URL``
     - URL do RabbitMQ: ``amqp://usuario:senha@host:porta/vhost``.
   * - ``RABBITMQ_DEFAULT_USER``, ``RABBITMQ_DEFAULT_PASS``
     - Usuário do RabbitMQ de desenvolvimento.
   * - ``RABBITMQ_EXCHANGE``, ``RABBITMQ_ROUTING_KEY``, ``RABBITMQ_QUEUE``
     - Exchange, routing key e fila principal. Devem ser os mesmos do
       Microsserviço.
   * - ``RABBITMQ_DEAD_LETTER_EXCHANGE``,
       ``RABBITMQ_DEAD_LETTER_ROUTING_KEY``, ``RABBITMQ_DEAD_LETTER_QUEUE``
     - Dead-letter da fila principal e fila de falhas (DLQ). Devem ser os
       mesmos do Microsserviço.
   * - ``RABBITMQ_RETRY_QUEUE``
     - Fila de espera antes de nova tentativa; só do integrador.
   * - ``MAX_TENTATIVAS_SINCRONIZACAO``
     - Quantas vezes uma mensagem passa pelo retry antes de ir para a DLQ
       (padrão ``10``).
   * - ``ESPERA_RETENTATIVA_SEGUNDOS``
     - Tempo de espera na fila de retry (padrão ``30``).

Os padrões dos nomes da topologia são os valores do Microsserviço; só é
preciso definir essas variáveis se os nomes mudarem.

Desenvolvimento
---------------

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``POSTGRES_DB``, ``POSTGRES_DB_CALENDARIO``,
       ``POSTGRES_USER``, ``POSTGRES_PASSWORD``
     - Bancos, usuário e senha do PostgreSQL do
       ``docker-compose-dev.yml``.
   * - ``PORT_WEB``
     - Porta do ``web`` no host.
   * - ``PORT_DEBUGPY``
     - Porta do debugpy no host.
   * - ``PORT_RABBITMQ_UI``
     - Porta da interface do RabbitMQ no host.
   * - ``TESTES_COM_POSTGRES``
     - ``1`` faz os testes usarem o PostgreSQL do ``.env`` em vez do
       SQLite. O ``make test-postgres`` já define; não vai no ``.env``.
