# SmartCampus - Gerenciamento de Dispositivos

## 1. Objetivo

O módulo de gerenciamento de dispositivos é responsável pelo
cadastro, consulta, localização e monitoramento da conectividade
dos dispositivos IoT presentes no ambiente universitário.

A solução utiliza bancos de dados NoSQL, priorizando
escalabilidade, desempenho e disponibilidade dos dados.

## 2. Tecnologias utilizadas

- Python 3.13
- FastAPI
- Pydantic
- MongoDB 8.0
- Redis 7.4
- PyMongo
- Docker
- Docker Compose
- Git e GitHub

## 3. Arquitetura da solução

A aplicação foi organizada em camadas para separar
as responsabilidades e facilitar a manutenção do código.

- Models: definição e validação dos dados.
- Routes: disponibilização dos endpoints REST.
- Services: regras de negócio e acesso aos bancos.
- Database: configuração da conexão com MongoDB.
- Redis Client: configuração da conexão com Redis.

O MongoDB é utilizado como fonte oficial e persistente
dos dados, enquanto o Redis atua como estrutura auxiliar
para consultas rápidas de conectividade.

A infraestrutura é executada em containers Docker,
facilitando a configuração e reprodução do ambiente.

## 4. Modelagem NoSQL

### 4.1 Collection devices

A collection devices armazena as informações cadastrais
e a última comunicação dos dispositivos.

Exemplo de documento no MongoDB, em Extended JSON:

```json
{
    "_id": "device001",
    "name": "Sensor de temperatura",
    "location": {
        "building": "Bloco A",
        "room": "Laboratorio 01"
    },
    "created_at": {
        "$date": "2026-11-30T20:00:00Z"
    },
    "last_seen": null
}
```

### 4.2 Descrição dos campos

| Campo | Tipo BSON | Descrição |
|---|---|---|
| _id | String | Identificador único do dispositivo |
| name | String | Nome do dispositivo |
| location | Document | Localização do dispositivo |
| location.building | String | Bloco universitário |
| location.room | String | Sala ou laboratório |
| created_at | Date | Data de cadastro |
| last_seen | Date ou Null | Última comunicação |

### 4.3 Justificativa da modelagem

A localização foi armazenada como um documento embutido
(embedded document), pois seus dados pertencem diretamente
ao dispositivo e normalmente são consultados em conjunto.

Essa abordagem evita consultas adicionais e simplifica
a recuperação das informações.

O identificador do dispositivo foi utilizado diretamente
como _id do MongoDB, aproveitando o índice único nativo
e evitando a criação de um identificador redundante.

As medições não são armazenadas em arrays dentro dos
dispositivos, evitando o crescimento ilimitado dos documentos.

As datas são armazenadas utilizando o padrão UTC.

## 5. Índices do MongoDB

### 5.1 Índice primário

- Nome: _id_
- Campo: _id
- Tipo: único

Utilizado para consultas por identificador e para impedir
o cadastro duplicado de dispositivos.

### 5.2 Índice de localização

- Nome: idx_device_location
- Campos: location.building e location.room
- Ordenação: crescente

Índice composto utilizado para apoiar consultas por bloco
ou pela combinação de bloco e sala.

A consulta somente por sala não é disponibilizada,
respeitando a ordem dos campos do índice composto.

### 5.3 Índice de conectividade

- Nome: idx_device_connectivity
- Campos: last_seen e _id
- Ordenação: crescente

Utilizado para apoiar consultas por última comunicação
e a ordenação dos dispositivos offline.

Os índices são criados automaticamente durante
a inicialização da aplicação.

## 6. Utilização do Redis

### 6.1 Estrutura de dados

Foi utilizado um Sorted Set para armazenar
a conectividade dos dispositivos.

Chave:

devices:last_seen

Cada membro representa o identificador de um dispositivo,
enquanto seu score representa o timestamp Unix da
última comunicação.

Exemplo:

| Member | Score |
|---|---|
| device001 | 1796065200 |
| device002 | 0 |

O score zero representa um dispositivo que nunca
realizou uma comunicação.

### 6.2 Justificativa do Sorted Set

O Sorted Set permite organizar os dispositivos
de acordo com o momento da última comunicação.

Principais operações utilizadas:

| Operação | Finalidade | Complexidade |
|---|---|---|
| ZADD | Registrar ou atualizar conectividade | O(log N) |
| ZCARD | Contar dispositivos | O(1) |
| ZCOUNT | Contar dispositivos por intervalo | O(log N) |

Essa estrutura permite obter um resumo de conectividade
sem recuperar individualmente todos os documentos.

### 6.3 Persistência

O Redis utiliza persistência AOF (Append Only File)
e um volume Docker dedicado.

O MongoDB também utiliza um volume persistente.

Essa configuração permite preservar os dados durante
a recriação normal dos containers.

### 6.4 Sincronização

Durante a inicialização da API, os dispositivos
armazenados no MongoDB são sincronizados com o Redis.

A sincronização é realizada em lotes de 500 registros,
reduzindo o consumo de memória.

As atualizações utilizam as operações $max no MongoDB
e GT no Redis para evitar que timestamps antigos
sobrescrevam registros mais recentes.

### 6.5 Tolerância a falhas

Caso o Redis esteja indisponível durante uma consulta
de resumo de conectividade, a aplicação utiliza
o MongoDB como alternativa (fallback).

O cadastro de dispositivos e a atualização da última
comunicação não dependem exclusivamente do Redis.

Falhas de sincronização são registradas em logs.

## 7. Identificação de dispositivos offline

Foi adotado um limite de inatividade de 300 segundos
(cinco minutos).

Um dispositivo é considerado offline quando:

- Nunca realizou uma comunicação.
- Sua última comunicação ocorreu há mais de cinco minutos.

A listagem oficial de dispositivos offline é realizada
diretamente no MongoDB, garantindo que a consulta
não dependa exclusivamente da integridade do cache.

O Redis é utilizado para gerar rapidamente um resumo
da quantidade de dispositivos online e offline.

## 8. Endpoints implementados

| Método | Endpoint | Descrição |
|---|---|---|
| POST | /devices | Cadastrar dispositivo |
| GET | /devices | Listar dispositivos |
| GET | /devices/{device_id} | Consultar dispositivo por ID |
| GET | /devices/offline | Listar dispositivos offline |
| GET | /devices/connectivity | Resumo de conectividade |
| GET | /health | Verificar disponibilidade dos serviços |

### 8.1 Cadastro de dispositivos

POST /devices

Exemplo de requisição:

```json
{
    "device_id": "device001",
    "name": "Sensor de temperatura",
    "location": {
        "building": "Bloco A",
        "room": "Laboratorio 01"
    }
}
```

Possíveis códigos de resposta:

- 201: dispositivo cadastrado.
- 409: dispositivo já cadastrado.
- 422: dados inválidos.

### 8.2 Consulta por identificador

GET /devices/device001

Retorna as informações do dispositivo solicitado.

Caso o dispositivo não exista, retorna HTTP 404.

### 8.3 Consulta por localização

GET /devices?building=Bloco%20A

GET /devices?building=Bloco%20A&room=Laboratorio%2001

Permite filtrar os dispositivos por bloco ou pela
combinação de bloco e sala.

### 8.4 Consulta de dispositivos offline

GET /devices/offline

Retorna os dispositivos que nunca se comunicaram
ou que ultrapassaram o limite de inatividade.

### 8.5 Resumo de conectividade

GET /devices/connectivity

Exemplo de resposta:

```json
{
    "total": 2,
    "online": 0,
    "offline": 2,
    "offline_timeout_seconds": 300,
    "source": "redis"
}
```

O campo source identifica o banco utilizado
para gerar o resumo.

## 9. Paginação

As consultas de listagem utilizam os parâmetros
skip e limit.

- skip: quantidade de registros ignorados.
- limit: quantidade máxima de registros retornados.
- Limite padrão: 20 registros.
- Limite máximo: 100 registros.

Exemplo:

GET /devices?skip=0&limit=20

A paginação evita o retorno de grandes volumes
de dados em uma única requisição.

A ordenação determinística contribui para a organização
dos resultados.

## 10. Validação dos dados

A validação das requisições é realizada pelo Pydantic.

Foram implementadas as seguintes regras:

- Campos obrigatórios.
- Limite máximo de 100 caracteres nos campos textuais.
- Remoção de espaços no início e no final dos campos.
- Rejeição de campos vazios.
- Bloqueio dos identificadores reservados offline
  e connectivity.
- Validação dos parâmetros de paginação.

O MongoDB também garante a unicidade do identificador
por meio do índice primário.

## 11. Testes realizados

Os testes funcionais foram realizados manualmente
utilizando o Swagger UI e comandos Docker.

| Teste | Resultado |
|---|---|
| Conexão com MongoDB | Aprovado |
| Conexão com Redis | Aprovado |
| Cadastro de dispositivo | Aprovado |
| Cadastro duplicado | Aprovado |
| Consulta por ID | Aprovado |
| Consulta de ID inexistente | Aprovado |
| Listagem por localização | Aprovado |
| Paginação | Aprovado |
| Listagem de dispositivos offline | Aprovado |
| Atualização da última comunicação | Aprovado |
| Sincronização com Redis | Aprovado |
| Resumo de conectividade | Aprovado |
| Fallback para MongoDB | Aprovado |
| Validação de identificadores reservados | Aprovado |
| Validação de campos vazios | Aprovado |

O fallback foi validado interrompendo temporariamente
o container Redis e realizando uma nova consulta
ao endpoint de resumo de conectividade.

## 12. Integração com o módulo de medições

O serviço de conectividade disponibiliza a função
update_last_seen para integração com o módulo de medições.

```python
from app.services.connectivity_service import update_last_seen

update_last_seen(device_id)
```

A função deverá ser chamada após o registro bem-sucedido
de uma medição válida.

Ela atualiza a última comunicação no MongoDB e tenta
atualizar o score correspondente no Redis.

Caso o dispositivo não exista, retorna False.

A integração definitiva depende da união dos módulos
de dispositivos e medições.

## 13. Execução do ambiente

Para construir e iniciar os containers:

```bash
docker compose up -d --build
```

Documentação interativa:

http://localhost:8000/docs

Verificação dos serviços:

http://localhost:8000/health

Para consultar o Sorted Set:

```bash
docker compose exec redis redis-cli ZRANGE devices:last_seen 0 -1 WITHSCORES
```

Para encerrar os containers:

```bash
docker compose down
```

## 14. Limitações e melhorias futuras

A solução foi desenvolvida para um ambiente acadêmico.

O resumo de conectividade utiliza consistência eventual,
pois falhas durante a atualização do Redis podem provocar
dessincronização temporária em relação ao MongoDB.

A persistência AOF, a sincronização durante a inicialização
e o fallback reduzem os impactos dessas falhas, mas não
garantem consistência imediata entre os bancos.

Como melhorias futuras, destacam-se:

- Sincronização periódica entre MongoDB e Redis.
- Paginação baseada em cursor para grandes volumes.
- Análise dos planos de execução com explain().
- Testes automatizados e testes de carga.
- Autenticação e autorização da API.
- Configuração de segurança para ambientes de produção.

## 15. Conclusão

O módulo de gerenciamento de dispositivos foi desenvolvido
utilizando MongoDB e Redis de forma complementar.

A modelagem documental, os índices compostos, a paginação
e o uso de Sorted Set contribuem para uma arquitetura
preparada para o crescimento do volume de dados.

A separação de responsabilidades e a estratégia de fallback
facilitam a manutenção e aumentam a tolerância a falhas
da aplicação.
