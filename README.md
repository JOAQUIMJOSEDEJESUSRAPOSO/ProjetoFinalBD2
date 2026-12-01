# SmartCampus API

## Documentacao tecnica das medicoes

Consulte [docs/measurements.md](docs/measurements.md) para modelagem,
consultas, paginacao, cache Redis e dados de exemplo.

Projeto final da disciplina de Sistemas de Banco de Dados II.

Sistema de monitoramento de dispositivos instalados em salas e laboratórios universitários.

## Tecnologias utilizadas

- Python 3.13
- FastAPI
- MongoDB 8.0
- Redis 7.4
- Docker
- Docker Compose

## Pré-requisitos

- Git
- Docker
- Docker Compose

## Como executar

Clone o repositório e acesse a pasta do projeto.

Execute o comando:

```bash
docker compose up -d --build
```

## Acessos

- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- Health Check: http://localhost:8000/health

## Encerrar a aplicação

```bash
docker compose down
```

## Arquitetura

O MongoDB será utilizado para persistência dos dispositivos e das medições. O Redis será utilizado para acesso rápido à última leitura conhecida e controle de conectividade dos dispositivos.

A aplicação utiliza Docker Compose para padronizar o ambiente de execução.
