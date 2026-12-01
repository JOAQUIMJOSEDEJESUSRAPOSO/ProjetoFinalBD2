from fastapi import APIRouter, HTTPException
from pymongo.errors import PyMongoError

from app.models.measurement import MeasurementCreate
from app.services.measurement_ingest import insert_measurement


router = APIRouter(prefix="/devices", tags=["Medições"])


@router.post("/{device_id}/measurements", status_code=201)
def register_measurement(device_id: str, measurement: MeasurementCreate):
    try:
        return insert_measurement(device_id, measurement)
    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível salvar a medição no MongoDB",
        ) from error

