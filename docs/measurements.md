# Medições: consultas, paginação e cache

## Collection `measurements`

Cada documento representa uma leitura de um dispositivo. O `device_id` usa o
mesmo identificador definido no módulo de dispositivos. O campo `timestamp` é
armazenado como BSON Date em UTC; valores de entrada com fuso são convertidos
para UTC e valores sem fuso são interpretados como UTC.

```json
{
  "_id": { "$oid": "66a000000000000000000001" },
  "device_id": "sensor-001",
  "timestamp": { "$date": "2026-11-30T13:00:00.000Z" },
  "temperature": 22.4,
  "energy_consumption": 0.18,
  "status": "normal"
}
```

Guardar uma medição por documento mantém o tamanho dos documentos do dispositivo
limitado, permite consultar e paginar o histórico no MongoDB e evita arrays que
crescem sem limite. O histórico é a fonte persistente; Redis guarda somente uma
cópia temporária da leitura mais recente.

## Endpoints

### Registrar uma leitura

`POST /devices/{device_id}/measurements`

O corpo mantém os campos existentes: `timestamp`, `temperature`,
`energy_consumption` e `status`. O servidor normaliza o horário para UTC,
grava o documento no MongoDB e retorna o `id` como texto.

### Consultar o histórico recente

`GET /devices/{device_id}/measurements?limit=20`

A ordenação é `timestamp` decrescente, com `_id` decrescente para desempatar
leituras com o mesmo horário. `limit` tem padrão 20 e aceita de 1 a 100.
Dispositivos sem medições retornam `items: []` e `next_cursor: null`.

Exemplo de resposta:

```json
{
  "items": [
    {
      "id": "66a000000000000000000001",
      "device_id": "sensor-001",
      "timestamp": "2026-11-30T13:00:00Z",
      "temperature": 22.4,
      "energy_consumption": 0.18,
      "status": "normal"
    }
  ],
  "next_cursor": null
}
```

### Filtrar por intervalo

Informe `start` e `end` juntos; ambos são inclusivos e aceitam data/hora ISO
8601. O início precisa ser anterior ou igual ao fim. Exemplos:

```text
GET /devices/sensor-001/measurements?start=2026-11-30T12:00:00Z&end=2026-11-30T14:00:00Z
GET /devices/sensor-001/measurements?start=2026-11-30T09:00:00-03:00&end=2026-11-30T11:00:00-03:00
```

Horários com offset são convertidos para UTC. Intervalos incompletos ou com
início posterior ao fim são rejeitados com HTTP 422.

### Continuar uma página

Quando há mais resultados que o `limit`, a resposta inclui `next_cursor`.
Envie o valor sem modificações na próxima requisição, mantendo o mesmo
dispositivo e o mesmo intervalo:

```text
GET /devices/sensor-001/measurements?limit=20&cursor=<next_cursor>
```

O cursor codifica `timestamp` e `_id` da última leitura da página, além do
dispositivo e do intervalo usados. A consulta seguinte busca leituras
anteriores a esse par ordenado, sem carregar o histórico para filtrar em
Python. Um cursor inválido ou usado com outro filtro retorna HTTP 400.

### Consultar a leitura mais recente

`GET /devices/{device_id}/measurements/latest`

Este endpoint consulta o cache Redis e, em caso de cache ausente ou Redis
indisponível, busca no MongoDB pela maior combinação de `timestamp` e `_id`.
Quando não existe leitura, retorna HTTP 404.

## Índice MongoDB

Na inicialização da API é criado, de forma idempotente, o índice composto
`idx_measurements_device_timestamp`:

```text
device_id ASC, timestamp DESC, _id DESC
```

Ele atende ao filtro por dispositivo, à ordenação de leituras recentes, aos
intervalos de tempo e à continuação pelo cursor. `_id` é o desempate único da
ordenação; não é criado um índice separado redundante para essas consultas.

## Cache Redis

- Chave: `measurement:latest:{device_id}`.
- Valor: JSON da leitura, incluindo `id` textual, `device_id`, `timestamp` UTC,
  `temperature`, `energy_consumption` e `status`.
- TTL: 3600 segundos.
- Leitura: um cache hit retorna a leitura; cache miss, valor inválido ou falha
  do Redis usa o MongoDB como fallback. Uma leitura encontrada no MongoDB
  também repovoa o cache.

O POST grava primeiro no histórico do MongoDB. A atualização do cache é um
script Lua atômico: compara `timestamp` e, em caso de empate, o `id`, e só
substitui o valor quando o novo par é mais recente. Uma falha no Redis não
impede a persistência da medição.

O módulo de conectividade atualiza `devices.last_seen` com o timestamp da
medição usando `$max`. A operação MongoDB devolve o maior valor persistido, e o
Sorted Set `devices:last_seen` é atualizado com `GT`. Assim, uma medição
atrasada continua no histórico, mas não regride o cache da última leitura, o
`last_seen` do dispositivo nem seu score de conectividade.

## Dados de exemplo e testes

O script usa dois `_id` fixos e `upsert` por `_id`, portanto pode ser executado
novamente sem duplicar as amostras:

```bash
docker compose exec api python scripts/seed_measurements.py
```

Os testes usam coleções e Redis falsos locais, sem depender de dados pessoais
ou serviços remotos. Para executá-los na imagem da API:

```bash
docker compose run --rm --no-deps --build api python -m unittest discover -s tests -v
```
