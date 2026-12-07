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
   * - ``AMBIENTE``
     - ``local`` ou ``test``. Aparece em cada linha de log.
   * - ``LOG_NIVEL``
     - Nível do log (``INFO``, ``DEBUG``, ...).
   * - ``DJANGO_SECRET_KEY``
     - Chave secreta do Django. Sem ela, o servidor não sobe.
   * - ``DJANGO_DEBUG``
     - ``1`` para desenvolvimento, ``0`` para produção.
   * - ``DJANGO_ALLOWED_HOSTS``
     - Hosts aceitos, separados por vírgula.

Bancos de dados
---------------

.. list-table::
   :header-rows: 1

   * - Variável
     - Descrição
   * - ``SGP_DB_NOME``, ``SGP_DB_USUARIO``, ``SGP_DB_SENHA``,
       ``SGP_DB_HOST``, ``SGP_DB_PORTA``
     - Conexão com o ``SGP_DB``.
   * - ``SGP_DB_SCHEMA``
     - Schema do integrador no ``SGP_DB`` (padrão
       ``integrador_calendario``).
   * - ``CALENDARIO_DB_NOME``, ``CALENDARIO_DB_USUARIO``,
       ``CALENDARIO_DB_SENHA``, ``CALENDARIO_DB_HOST``,
       ``CALENDARIO_DB_PORTA``
     - Conexão com o ``SGP_CALENDARIO_DB``.
   * - ``CALENDARIO_DB_SCHEMA``
     - Schema das tabelas do Calendário no ``SGP_CALENDARIO_DB``, onde fica
       a ``outbox`` (padrão ``calendario``). Deve ser o mesmo usado pelo
       Microsserviço.

Sem ``SGP_DB_NOME`` ou ``CALENDARIO_DB_NOME``, o banco correspondente cai
para SQLite em memória.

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
   * - ``PORT_WEB``
     - Porta do ``web`` no host.
   * - ``PORT_DEBUGPY``
     - Porta do debugpy no host.
   * - ``PORT_RABBITMQ_UI``
     - Porta da interface do RabbitMQ no host.
   * - ``TESTES_COM_POSTGRES``
     - ``1`` faz os testes usarem o PostgreSQL do ``.env`` em vez do
       SQLite. O ``make test-postgres`` já define; não vai no ``.env``.
