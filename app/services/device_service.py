from datetime import datetime, timezone
from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError
from fastapi import HTTPException
from app.services.connectivity_service import (
    register_connectivity
)

from app.database import db
from app.models.device import DeviceCreate


devices_collection = db["devices"]


def create_device_indexes():
    devices_collection.create_index(
        [
            ("location.building", ASCENDING),
            ("location.room", ASCENDING)
        ],
        name="idx_device_location"
    )

    devices_collection.create_index(
        [
            ("last_seen", ASCENDING),
            ("_id", ASCENDING)
        ],
        name="idx_device_connectivity"
    )


def create_device(device: DeviceCreate):
    document = {
        "_id": device.device_id,
        "name": device.name,
        "location": device.location.model_dump(),
        "created_at": datetime.now(timezone.utc),
        "last_seen": None
    }

    try:
        devices_collection.insert_one(document)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Dispositivo ja cadastrado"
        )
    register_connectivity(device.device_id)

    document["device_id"] = document.pop("_id")

    return document

def get_device(device_id: str):
    document = devices_collection.find_one(
        {"_id": device_id}
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Dispositivo nao encontrado"
        )

    document["device_id"] = document.pop("_id")

    return document


def list_devices(
    building: str | None = None,
    room: str | None = None,
    skip: int = 0,
    limit: int = 20
):
    query = {}

    if building:
        query["location.building"] = building

    if room:
        query["location.room"] = room

    documents = (
        devices_collection.find(query)
        .sort("_id", ASCENDING)
        .skip(skip)
        .limit(limit)
    )

    devices = []

    for document in documents:
        document["device_id"] = document.pop("_id")
        devices.append(document)

    return devices
