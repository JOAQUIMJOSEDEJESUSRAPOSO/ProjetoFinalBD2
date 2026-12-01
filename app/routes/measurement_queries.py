from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pymongo.errors import PyMongoError

from app.models.measurement import MeasurementPage, MeasurementResponse
from app.services.measurement_cache import get_latest_measurement
from app.services.measurement_service import (
    list_measurements,
    measurements_collection,
    normalize_utc,
)


router = APIRouter(prefix="/devices", tags=["Medições"])


@router.get(
    "/{device_id}/measurements",
    response_model=MeasurementPage,
)
def get_device_measurements(
    device_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    start: datetime | None = None,
    end: datetime | None = None,
    cursor: str | None = None,
):
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=422,
            detail="O limite deve estar entre 1 e 100 medições",
        )

    if (start is None) != (end is None):
        raise HTTPException(
            status_code=422,
            detail="Informe início e fim juntos para filtrar por intervalo",
        )

    if start is not None:
        start = normalize_utc(start)
        end = normalize_utc(end)

    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=422,
            detail="O início do intervalo deve ser anterior ou igual ao fim",
        )

    try:
        return list_measurements(device_id, limit, start, end, cursor)
    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar as medições no MongoDB",
        ) from error


@router.get(
    "/{device_id}/measurements/latest",
    response_model=MeasurementResponse,
)
def get_latest_device_measurement(device_id: str):
    try:
        measurement = get_latest_measurement(
            device_id, measurements_collection
        )
    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar a última medição no MongoDB",
        ) from error

    if measurement is None:
        raise HTTPException(
            status_code=404,
            detail="Nenhuma medição encontrada para este dispositivo",
        )

    return measurement
