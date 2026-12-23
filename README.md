# SME-SGP-Calendario-Integrador

Integrador do Calendário Escolar com o SGP legado. Consome do RabbitMQ as
mensagens de sincronização publicadas pelo SME-SGP-Calendario-Microsservico,
lê o payload na `outbox` do SGP_CALENDARIO_DB e aplica a alteração no SGP_DB,
de forma idempotente e na ordem correta.

O projeto executa somente como consumidor: a API HTTP expõe apenas o health
check e a documentação, sem endpoints de negócio.

## Processos

A mesma imagem roda dois processos:

| Processo | Comando | Responsabilidade |
|----------|---------|------------------|
| `web` | gunicorn (`runserver` em desenvolvimento) | Health check e documentação da API |
| `worker` | `celery -A config worker` | Consumo das mensagens do RabbitMQ |

## Bancos de dados

| Alias Django | Banco | Acesso |
|--------------|-------|--------|
| `default` | SGP_DB (legado), no schema `integrador_calendario` | Escrita; recebe as migrations, só no schema do integrador |
| `calendario` | SGP_CALENDARIO_DB, no schema `calendario` | Somente leitura; nunca recebe migrations |

O roteador `config/routers.py` impede migrations no banco `calendario`.

## Estrutura

```
apps/
  core/          Health check e utilidades compartilhadas
  integrador/    Sincronização do Calendário com o SGP_DB
    domain/      Mensagem, registro da outbox e política (sem Django)
    services/    Orquestrador, retentativas e mapeadores para o legado
    consumers/   Topologia do RabbitMQ e consumidor (ack, retry, DLQ)
    persistence/ Controle de sequência, outbox e legado (único acesso a banco)
config/          Settings, Celery, roteador de bancos e rotas
docs/            Documentação Sphinx
requirements/    base.txt (produção) e local.txt (desenvolvimento)
scripts/         Pre-commit, testes no Docker, bancos de dev e migrations
testes/          Testes E2E
```

Componentes do C3 do worker de sincronização (Portal de Arquitetura):

| Componente | Módulo |
|------------|--------|
| EventConsumer | `apps/integrador/consumers/consumidor.py` |
| SynchOrchestrator | `apps/integrador/services/orquestrador.py` |
| LegacyMapper | `apps/integrador/services/mapeadores/` |
| RetryManager | `apps/integrador/services/retentativas.py` |
| LegacyRepository | `apps/integrador/persistence/repositorio_legado.py` |

Fluxo de uma mensagem: o consumidor recebe o `transaction_id`, o orquestrador
lê o registro na `outbox` e, numa transação do SGP_DB, trava o controle do
registro, aplica a próxima sequência, descarta a repetida ou antiga e adia a
que chegou antes da hora. O `ack` vem depois do commit; adiadas e falhas
transitórias vão para a fila de retry, e mensagens inválidas ou sem mais
tentativas vão para a DLQ. Detalhes em `docs/estrutura.rst`.

## Padrões

- **Camadas:** `domain` não importa Django; `services` não importa DRF;
  `consumers` só faz `ack`, retry e envio à DLQ; só `persistence` acessa
  banco e devolve tipos primitivos.
- **Idempotência:** `controle_sincronizacao` guarda a última sequência por
  registro, gravada na mesma transação do legado; o `ack` vem depois do
  commit. Sem Inbox Pattern.
- **Ordem:** próxima sequência é aplicada, a repetida ou antiga é
  descartada e a adiantada vai para o retry, sem bloquear outros registros.
  `SELECT ... FOR UPDATE` serializa réplicas com o mesmo registro.
- **Erros:** mensagem fora do contrato e tabela ou coluna inexistente no
  legado vão direto para a DLQ; lacuna, outbox ainda sem o registro,
  registro apontado ainda fora do legado e falha de banco vão para o retry,
  até `MAX_TENTATIVAS_SINCRONIZACAO`.
- **Gravação no legado:** upsert pelo `codigo_uuid`, com `id` gerado pelo
  legado, e exclusão lógica. Tabela sem a coluna `excluido` tem a linha
  apagada.
- **Chaves estrangeiras:** gravadas com o id do legado, achado pelo
  `<campo>_codigo_uuid` do payload. DRE e UE vêm com o código EOL e,
  quando a coluna do legado aponta para `dre` ou `ue`, são gravadas com o
  id que tem esse código no legado. Modalidade é repassada. As exceções
  ao padrão ficam em `apps/integrador/persistence/regras_legado.py`.
- **Novas tabelas:** o payload vai para a tabela de mesmo nome no legado,
  coluna a coluna, sem o `id`. Só quando um nome difere a tabela
  entra em `MAPEADORES` (`apps/integrador/services/mapeadores/__init__.py`),
  com `renomear` ou `ignorar`.
- **Logs:** em JSON, pelo SME Sidecar SDK. O `request_id` de cada linha é o
  `transaction_id` da mensagem. Mostram tabela, id e sequência, nunca o
  payload.
- **Código:** pt-br, docstrings no padrão Google, black + ruff + mypy com
  79 colunas e cobertura mínima de 80%.

Detalhes em `docs/padroes.rst`.

## Pré-requisitos

- Docker e Docker Compose
- GNU Make
- Python 3.12, para o ambiente virtual, o VS Code e o pre-commit no host

## Configuração

Copie o exemplo e preencha os valores:

```bash
cp .env.example .env
```

| Variável | Descrição |
|----------|-----------|
| `SME_SERVICE_NAME`, `SME_SERVICE_VERSION`, `SME_ENVIRONMENT` | Nome, versão e ambiente do serviço nos logs e traces. |
| `SME_LOG_LEVEL` | Nível do log (`INFO`, `DEBUG`, ...). Sem ela, o SDK usa `ERROR`. |
| `SME_LOG_FORMAT` | `json` (padrão) ou `console`. |
| `SME_OTEL_ENABLED` | `true` liga o tracing (padrão `false`). |
| `SME_OTEL_EXPORTER_OTLP_ENDPOINT`, `SME_OTEL_EXPORTER_OTLP_HEADERS`, `SME_OTEL_EXPORTER_OTLP_INSECURE` | Collector OTLP, autenticação e uso sem TLS. |
| `SME_BROKER_URL`, `SME_LOG_QUEUE` | Broker e fila de logs. Sem a fila, os logs saem só no console. |
| `DJANGO_SECRET_KEY` | Chave secreta do Django. Sem ela, o servidor não sobe. |
| `DJANGO_DEBUG` | `1` para desenvolvimento, `0` para produção. |
| `DJANGO_ALLOWED_HOSTS` | Hosts aceitos, separados por vírgula. |
| `URL_BANCO_SGP_DB` | Conexão com o SGP_DB: `postgresql://usuario:senha@host:porta/nome_banco`. |
| `SGP_DB_SCHEMA_CONTROLE_SINCRONIZACAO` | Schema da tabela `controle_sincronizacao` no SGP_DB (padrão `integrador_calendario`). |
| `SGP_DB_SCHEMA_TABELAS_LEGADO` | Schema das tabelas do legado no SGP_DB (padrão `public`). |
| `URL_BANCO_CALENDARIO` | Conexão com o SGP_CALENDARIO_DB, no mesmo formato. |
| `CALENDARIO_DB_SCHEMA` | Schema das tabelas do Calendário no SGP_CALENDARIO_DB, onde fica a `outbox` (padrão `calendario`). Deve ser o mesmo usado pelo Microsserviço. |
| `DB_POOL_MINIMO`, `DB_POOL_MAXIMO` | Conexões mantidas e máximas no pool, por banco e por processo (padrão `1` e `4`). |
| `DB_TIMEOUT_CONEXAO_SEGUNDOS` | Espera por uma conexão (padrão `10`). |
| `DB_TIMEOUT_CONSULTA_SEGUNDOS` | Duração máxima de um comando SQL, com a espera por lock (padrão `30`). |
| `MODO_GRAVACAO_LEGADO` | `simulado` (padrão) só registra em log; `real` grava nas tabelas do legado. |
| `POSTGRES_DB`, `POSTGRES_DB_CALENDARIO`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Bancos, usuário e senha do PostgreSQL de desenvolvimento. |
| `CELERY_BROKER_URL` | URL do RabbitMQ: `amqp://usuario:senha@host:porta/vhost`. |
| `RABBITMQ_DEFAULT_USER`, `RABBITMQ_DEFAULT_PASS` | Usuário do RabbitMQ de desenvolvimento. |
| `RABBITMQ_EXCHANGE`, `RABBITMQ_ROUTING_KEY`, `RABBITMQ_QUEUE` | Exchange, routing key e fila principal; os mesmos do Microsserviço. |
| `RABBITMQ_DEAD_LETTER_EXCHANGE`, `RABBITMQ_DEAD_LETTER_ROUTING_KEY`, `RABBITMQ_DEAD_LETTER_QUEUE` | Dead-letter da fila principal e fila de falhas (DLQ); os mesmos do Microsserviço. |
| `RABBITMQ_RETRY_QUEUE` | Fila de espera antes de nova tentativa; só do integrador. |
| `MAX_TENTATIVAS_SINCRONIZACAO` | Passagens pelo retry antes da DLQ (padrão `10`). |
| `ESPERA_RETENTATIVA_SEGUNDOS` | Espera na fila de retry (padrão `30`). |
| `PORT_WEB`, `PORT_DEBUGPY`, `PORT_RABBITMQ_UI` | Portas expostas no host em desenvolvimento. |

No `docker-compose-dev.yml`, um único PostgreSQL atende os dois bancos: o
host é `banco`, a porta é `5432`, e as duas URLs usam os valores de
`POSTGRES_USER` e `POSTGRES_PASSWORD`.
O host do RabbitMQ é `rabbitmq`, porta `5672`. O `.env` nunca é commitado.

Caracteres especiais no usuário ou na senha vão codificados na URL (`@`
vira `%40`). Sem `URL_BANCO_SGP_DB` ou `URL_BANCO_CALENDARIO`, o banco
correspondente cai para SQLite em memória.

### Ambientes

- **Local:** variáveis no `.env`, lido pelo Docker Compose.
- **TEST (QA):** variáveis injetadas no pod a partir do gerenciador de
  segredos corporativo. O código só lê variáveis de ambiente; nenhum segredo
  fica no repositório.

## Executar com Docker

```bash
make build
make run
make migrate
```

O health fica em `http://localhost:<PORT_WEB>/api/v1/health/`, o debugpy
escuta em `<PORT_DEBUGPY>` e a interface do RabbitMQ fica em
`http://localhost:<PORT_RABBITMQ_UI>/`. O código é montado nos containers;
o `web` recarrega sozinho, e o `worker` precisa ser reiniciado
(`docker compose -f docker-compose-dev.yml restart worker`).

Para acompanhar o worker e parar tudo:

```bash
make worker
make stop
```

Na primeira subida, `scripts/banco/inicializar_bancos_dev.sh` cria o schema
do integrador e o banco do Calendário. Ele só roda com o volume vazio; para
recriar, use `docker compose -f docker-compose-dev.yml down -v`.

Para testar a imagem de produção (gunicorn, usuário não-root), com bancos e
broker externos:

```bash
docker compose up -d --build
```

### Comandos do Makefile

| Comando | O que faz |
|---------|-----------|
| `make run` | Sobe web, worker, banco e RabbitMQ em segundo plano |
| `make worker` | Acompanha o log do worker |
| `make build` | Reconstrói a imagem de desenvolvimento |
| `make stop` | Para e remove os containers |
| `make test` | Roda os testes |
| `make test-postgres` | Roda os testes que precisam de PostgreSQL (concorrência, conexão e gravação) |
| `make lint` | Roda black, ruff e mypy |
| `make coverage` | Roda os testes com cobertura mínima de 80% |
| `make schema` | Valida e gera o schema OpenAPI em `schema.yml` |
| `make docs` | Gera a documentação Sphinx em `docs/_build/html/` |
| `make migrate` | Aplica as migrations no SGP_DB |
| `make makemigrations` | Cria migrations a partir dos models |

Todos rodam dentro do container de desenvolvimento. Os testes usam SQLite em
memória e não dependem do banco nem do RabbitMQ. A exceção são os testes de
concorrência, conexão e gravação no legado, marcados com `@pytest.mark.postgres`: eles
precisam do PostgreSQL, ficam de fora no `make test` e rodam com
`make test-postgres`, que cria um banco de teste no PostgreSQL do compose.

## Ambiente local

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements/local.txt
pre-commit install
```

No Windows (PowerShell), ative com `.\.venv\Scripts\Activate.ps1`.

## Testes e qualidade

```bash
make coverage
./scripts/executar_testes_docker.sh
```

O script faz o mesmo que `make coverage` e serve para ambientes sem `make`,
como o pipeline de CI.

O pre-commit roda black, ruff e mypy a cada commit. Para verificar todos os
arquivos:

```bash
./scripts/executar_precommit.sh
```

Testes E2E ficam em `testes/`.

## Autenticação

Não há rotas protegidas: o projeto não expõe endpoints de negócio. A
permissão padrão do DRF bloqueia qualquer rota nova; o health, o schema e o
Swagger liberam o acesso na própria view.

## Endpoints

| Método | Rota | Autenticação | Descrição |
|--------|------|--------------|-----------|
| GET | `/api/v1/health/` | Pública | Retorna `{"status": "ok"}` para liveness e readiness |
| GET | `/api/v1/schema/` | Pública | Schema OpenAPI 3 |
| GET | `/api/v1/docs/` | Pública | Swagger UI |

## Documentação

A documentação técnica fica em `docs/`, em Sphinx:

```bash
make docs
```

Abra `docs/_build/html/index.html` no navegador.

## Observações por sistema operacional

- **Windows:** rode os scripts `.sh` pelo Git Bash
  (`& "C:\Program Files\Git\bin\bash.exe" scripts/<script>.sh`). O comando
  `bash` do PowerShell costuma ser o do WSL.
- **Mac com Apple Silicon:** os composes fixam `linux/amd64`. Ative em
  Docker Desktop → Settings → General a opção
  *Use Rosetta for x86_64/amd64 emulation on Apple Silicon*.
