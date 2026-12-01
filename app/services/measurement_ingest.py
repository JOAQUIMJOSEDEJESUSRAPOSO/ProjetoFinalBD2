import logging

from pymongo.errors import PyMongoError

from app.database import db
from app.models.measurement import MeasurementCreate
from app.services.connectivity_service import update_last_seen
from app.services.measurement_cache import cache_latest_measurement
from app.services.measurement_service import serialize_measurement


logger = logging.getLogger(__name__)
measurements_collection = db["measurements"]


def insert_measurement(device_id: str, measurement: MeasurementCreate) -> dict:
    document = measurement.model_dump()
    document["device_id"] = device_id
    result = measurements_collection.insert_one(document)
    document["_id"] = result.inserted_id
    saved_measurement = serialize_measurement(document)

    cache_latest_measurement(saved_measurement)
    try:
        update_last_seen(device_id, saved_measurement["timestamp"])
    except PyMongoError:
        logger.warning(
            "Falha ao atualizar a última comunicação do dispositivo %s",
            device_id,
            exc_info=True,
        )

    return saved_measurement
