Padrões adotados
================

O projeto segue o guia de padrões Python + Django da SME.

Código
------

- Código, rotas, logs e documentação em pt-br.
- Apps em ``apps/``; configuração em ``config/``.
- Docstrings no padrão Google em todas as classes e funções públicas.
- Tipagem obrigatória: mypy com ``disallow_untyped_defs``.

Camadas
-------

.. list-table::
   :header-rows: 1

   * - Camada
     - Regra
   * - ``domain``
     - Regras puras, sem Django: formato da mensagem, registro da outbox,
       política de ordem e exceções.
   * - ``services``
     - Orquestra repositórios e domínio. Não importa DRF nem Django HTTP.
   * - ``consumers``
     - Só mensageria: ``ack``, retry e envio à fila de falhas. Nenhuma regra
       de sincronização.
   * - ``persistence``
     - Único acesso a banco. Devolve ``dict`` e tipos primitivos, nunca
       instâncias de model. A outbox é lida com SQL parametrizado.
   * - ``api``
     - Só o health; nenhum endpoint de negócio.

Sincronização
-------------

Idempotência
   A tabela ``controle_sincronizacao`` guarda a última sequência aplicada
   por registro (``tabela``, ``id_registro``). A gravação no legado e a
   atualização da sequência acontecem na mesma transação do ``SGP_DB``, e o
   ``ack`` só vem depois do commit. Uma mensagem entregue de novo encontra a
   sequência já aplicada e é descartada. Não há Inbox Pattern.

Ordem
   A sequência de cada registro vem da ``outbox`` e é comparada com a última
   aplicada:

   .. list-table::
      :header-rows: 1

      * - Situação
        - Decisão
      * - Próxima sequência
        - Aplicar
      * - Sequência igual ou menor que a última
        - Descartar
      * - Sequência adiantada (lacuna)
        - Adiar: a mensagem vai para o retry

   Uma lacuna só segura o próprio registro; os demais seguem normalmente.

Concorrência
   O controle do registro é criado com ``INSERT ... ON CONFLICT DO
   NOTHING`` e travado com ``SELECT ... FOR UPDATE``. Duas réplicas do
   worker com mensagens do mesmo registro são serializadas pelo banco.

Erros e retentativas
   .. list-table::
      :header-rows: 1

      * - Erro
        - Tipo
        - Destino
      * - Corpo fora do contrato, coluna a renomear ausente do payload,
          ``codigo_uuid`` divergente, tabela ou coluna inexistente no
          legado, chave estrangeira sem ``codigo_uuid``
        - Permanente
        - Fila de falhas (DLQ)
      * - Lacuna de sequência, ``transaction_id`` ainda fora da outbox,
          registro a excluir ou registro apontado por chave estrangeira
          ausente do legado, falha de banco
        - Transitório
        - Fila de retry

   Cada passagem pelo retry soma 1 ao cabeçalho ``x-tentativas``. Depois de
   ``MAX_TENTATIVAS_SINCRONIZACAO``, a mensagem vai para a DLQ. A espera no
   retry vai em cada mensagem (``expiration``), e não como argumento da
   fila; assim, mudar ``ESPERA_RETENTATIVA_SEGUNDOS`` não exige recriar a
   fila no RabbitMQ.

Gravação no legado
   ``INSERIR`` e ``ALTERAR`` fazem upsert pelo ``codigo_uuid``; o legado gera
   o próprio ``id``. ``EXCLUIR`` marca ``excluido`` e grava a data e a
   autoria. Se a tabela não tem a coluna ``excluido``, como
   ``fechamento_reabertura_bimestre``, a linha é apagada. Os nomes de
   schema, tabela e coluna entram no SQL com ``psycopg.sql.Identifier``, e
   os valores, como parâmetros.

Estrutura do legado
   As colunas e as chaves estrangeiras vêm do catálogo do ``SGP_DB``. As
   colunas de auditoria e ``excluido`` são descartadas quando a tabela do
   legado não as tem. A falta de qualquer outra coluna é erro permanente,
   para nenhum dado ser perdido sem aviso.

Chaves estrangeiras
   Os ids diferem entre os bancos. Por isso, cada chave do payload
   (``tipo_calendario_id``) vem com o ``codigo_uuid`` do registro apontado
   (``tipo_calendario_codigo_uuid``), e o Integrador grava o id que esse
   registro tem no legado. Se ele ainda não existe, a mensagem vai para o
   retry. DRE e UE vêm com o código EOL: se a coluna do legado aponta para
   ``dre`` ou ``ue``, o Integrador grava o id que tem esse código no
   legado (``dre.dre_id``, ``ue.ue_id``); se não aponta, grava o código.
   Modalidade é gravada com o valor do payload.

Regras do legado
   As exceções ao padrão de gravação ficam em
   ``persistence/regras_legado.py``: colunas descartadas quando o legado
   não as tem (``COLUNAS_OPCIONAIS``), chaves gravadas sem tradução
   (``COLUNAS_REPASSADAS``), chaves traduzidas pelo código EOL
   (``COLUNA_CODIGO_EOL``) e chaves que o legado usa sem constraint
   (``REFERENCIAS_SEM_CONSTRAINT``). Outra tabela traduzida por código
   de origem é uma entrada em ``COLUNA_CODIGO_EOL``.

Modo de gravação
   ``MODO_GRAVACAO_LEGADO=simulado`` (padrão) só registra em log o que seria
   gravado; ``real`` grava no ``SGP_DB``. O controle de sequência é gravado
   nos dois modos.

Conexões com o banco
   Cada banco tem um pool de conexões. O consumidor devolve a conexão ao
   pool antes e depois de cada mensagem, e o pool testa a conexão ao
   entregá-la. Depois de uma queda do banco, a próxima mensagem recebe uma
   conexão nova, e o consumo continua sem reiniciar o worker. Estourar o
   tempo de conexão ou de consulta é falha transitória.

Novas tabelas
   O payload vai para a tabela de mesmo nome no legado, coluna a coluna,
   sem o ``id``, que é gerado pelo legado. Tabela nova com os mesmos nomes
   do legado não exige código. Quando um nome difere, a tabela ganha
   uma entrada em ``MAPEADORES`` (``services/mapeadores/__init__.py``),
   com ``renomear`` e, se preciso, ``ignorar``. Exemplo:
   ``tipo_calendario`` renomeia ``modalidade_id`` para ``modalidade``.
   Chave estrangeira sem constraint no legado entra em
   ``REFERENCIAS_SEM_CONSTRAINT`` (``persistence/regras_legado.py``).

Logs
----

- O SME Sidecar SDK é inicializado no ``ready()`` do app ``core``, no
  ``web`` e no ``worker``, e formata os logs em JSON.
- Cada linha traz o serviço, o ambiente e o nome do módulo.
- O consumidor usa o ``transaction_id`` da mensagem como id de correlação.
  Ele sai no campo ``request_id`` de todos os logs da mensagem: leitura da
  ``outbox``, gravação, retry e DLQ.
- Com ``SME_OTEL_ENABLED=true``, cada mensagem gera um span
  ``processar_mensagem``.
- Os logs da sincronização mostram tabela, id do registro e sequência,
  nunca o conteúdo do payload, para não expor dados pessoais.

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
- O RabbitMQ é substituído pelo transporte em memória do kombu, a outbox
  por um repositório em memória e o legado pelo repositório simulado.
- ``test_criterios.py`` cobre os critérios de aceite: mensagem repetida,
  mensagem antiga, mensagens fora de ordem e lacuna que não bloqueia
  outros registros.
- Os testes de concorrência, conexão e gravação no legado são marcados com
  ``@pytest.mark.postgres`` e rodam com ``make test-postgres``, porque
  dependem do PostgreSQL.
- ``test_fluxo_legado.py`` também usa o RabbitMQ: publica o
  ``transaction_id``, consome como o worker e confere a linha no legado, o
  retry e a DLQ. As filas e os bancos são só do teste.

Configuração
------------

- Todo valor que muda entre ambientes vem de variável de ambiente.
- O ``.env`` nunca é commitado; o ``.env.example`` tem só placeholders.
- Sem Django Admin.
