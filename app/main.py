from fastapi import FastAPI
from app.routes.measurements import router as measurements_router
from app.routes.measurement_queries import router as measurement_queries_router
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError
from contextlib import asynccontextmanager
from app.routes.devices import router as devices_router
from app.services.device_service import create_device_indexes
from app.services.connectivity_service import sync_connectivity
from app.services.measurement_indexes import create_measurement_indexes

from app.database import mongo_client
from app.redis_client import redis_client

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_device_indexes()
    create_measurement_indexes()
    sync_connectivity()
    yield

app = FastAPI(
    title="SmartCampus API",
    description="API de monitoramento de dispositivos universitarios",
    version="1.0.0",
    lifespan=lifespan
)

app.include_router(devices_router)
app.include_router(measurements_router)
app.include_router(measurement_queries_router)


@app.get("/", tags=["Sistema"])
def root():
    return {
        "message": "Bem-vindo a SmartCampus API",
        "status": "running"
    }


@app.get("/health", tags=["Sistema"])
def health_check():
    status = {
        "api": "ok",
        "mongodb": "ok",
        "redis": "ok"
    }

    try:
        mongo_client.admin.command("ping")
    except PyMongoError:
        status["mongodb"] = "error"

    try:
        redis_client.ping()
    except RedisError:
        status["redis"] = "error"

    healthy = all(value == "ok" for value in status.values())

    return JSONResponse(
        content=status,
        status_code=200 if healthy else 503
    )
