SME-SGP-Calendario-Integrador
=============================

Integrador do Calendário Escolar com o SGP legado. Consome do RabbitMQ as
mensagens de sincronização publicadas pelo SME-SGP-Calendario-Microsservico,
lê o payload na ``outbox`` do ``SGP_CALENDARIO_DB`` e aplica a alteração no
``SGP_DB``, de forma idempotente e na ordem correta.

O projeto executa somente como consumidor. A API HTTP expõe apenas o health
check; a documentação dela fica no Swagger, em ``/api/v1/docs/``.

.. toctree::
   :maxdepth: 2
   :caption: Conteúdo

   execucao_local
   estrutura
   padroes
   variaveis_ambiente
