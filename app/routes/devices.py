from fastapi import APIRouter, status, Query, HTTPException

from app.models.device import DeviceCreate, DeviceResponse
from app.services.device_service import (
    create_device,
    get_device,
    list_devices
)
from app.services.connectivity_service import (
    list_offline_devices
)
from app.services.connectivity_service import (
    get_cached_connectivity_summary
)


router = APIRouter(
    prefix="/devices",
    tags=["Dispositivos"]
)


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED
)
def register_device(device: DeviceCreate):
    return create_device(device)


@router.get("", response_model=list[DeviceResponse])
def get_devices(
    building: str | None = None,
    room: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100)
):
    if room and not building:
        raise HTTPException(
            status_code=400,
            detail="Informe o bloco para consultar por sala"
        )

    return list_devices(building, room, skip, limit)

@router.get("/offline", response_model=list[DeviceResponse])
def get_offline_devices(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100)
):
    return list_offline_devices(skip, limit)

@router.get("/connectivity")
def connectivity_summary():
    return get_cached_connectivity_summary()

@router.get("/{device_id}", response_model=DeviceResponse)
def find_device(device_id: str):
    return get_device(device_id)