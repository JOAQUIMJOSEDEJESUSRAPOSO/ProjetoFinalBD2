from fastapi import APIRouter, HTTPException
from pymongo.errors import PyMongoError

from app.database import db
from app.models.measurement import MeasurementCreate


router = APIRouter(prefix="/devices", tags=["Medições"])


@router.post("/{device_id}/measurements", status_code=201)
def register_measurement(device_id: str, measurement: MeasurementCreate):
    document = measurement.model_dump()
    document["device_id"] = device_id

    try:
        result = db["measurements"].insert_one(document)
    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível salvar a medição no MongoDB",
        ) from error

    return {
        "id": str(result.inserted_id),
        "device_id": device_id,
        **measurement.model_dump(),
    }

