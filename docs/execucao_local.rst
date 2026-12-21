Execução local
==============

Pré-requisitos
--------------

- Docker e Docker Compose
- GNU Make
- Python 3.12, para o ambiente virtual e o pre-commit no host

Configuração
------------

Copie o ``.env.example`` para ``.env`` e preencha os valores. As variáveis
estão descritas em :doc:`variaveis_ambiente`.

No ``docker-compose-dev.yml``, um único PostgreSQL atende os dois bancos: o
host é ``banco`` e a porta é ``5432``. O RabbitMQ fica em ``rabbitmq``, porta
``5672``.

Subir o ambiente
----------------

.. code-block:: bash

   make build
   make run
   make migrate

O ``make run`` sobe quatro serviços:

.. list-table::
   :header-rows: 1

   * - Serviço
     - O que faz
   * - ``web``
     - ``runserver`` com debugpy; responde o health check
   * - ``worker``
     - ``celery -A config worker``; consome as mensagens do RabbitMQ
   * - ``banco``
     - PostgreSQL com o ``SGP_DB`` e o ``SGP_CALENDARIO_DB`` de
       desenvolvimento
   * - ``rabbitmq``
     - Broker, com a interface de gerenciamento

Na primeira subida, ``scripts/banco/inicializar_bancos_dev.sh`` cria o
schema ``integrador_calendario`` no ``SGP_DB`` e o banco do Calendário com o
schema ``calendario``. O script só roda com o volume vazio; para recriar,
use ``docker compose -f docker-compose-dev.yml down -v``.

Endereços
---------

.. list-table::
   :header-rows: 1

   * - Endereço
     - Conteúdo
   * - ``http://localhost:<PORT_WEB>/api/v1/health/``
     - Health check
   * - ``http://localhost:<PORT_WEB>/api/v1/docs/``
     - Swagger UI
   * - ``http://localhost:<PORT_RABBITMQ_UI>/``
     - Interface do RabbitMQ

O código é montado nos containers. O ``web`` recarrega sozinho; o
``worker`` precisa ser reiniciado
(``docker compose -f docker-compose-dev.yml restart worker``).

Ambiente virtual e pre-commit
-----------------------------

.. code-block:: bash

   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements/local.txt
   pre-commit install

No Windows (PowerShell), ative com ``.\.venv\Scripts\Activate.ps1``.

Testes e qualidade
------------------

.. code-block:: bash

   make test
   make lint
   make coverage

Os testes usam SQLite em memória e não dependem do banco nem do RabbitMQ.
A cobertura mínima é de 80%.

Os testes de concorrência, conexão e gravação no legado, marcados com
``@pytest.mark.postgres``, precisam do PostgreSQL. Eles ficam de fora no
``make test`` e rodam com o comando abaixo, que cria um banco de teste no PostgreSQL do
compose:

.. code-block:: bash

   make test-postgres
