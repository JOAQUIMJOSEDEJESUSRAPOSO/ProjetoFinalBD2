from datetime import datetime
from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator
)


class Location(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    building: str = Field(min_length=1, max_length=100)
    room: str = Field(min_length=1, max_length=100)


class DeviceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    device_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    location: Location

    @field_validator("device_id")
    @classmethod
    def validate_device_id(cls, value: str):
        if value.lower() in {"offline", "connectivity"}:
            raise ValueError("Identificador reservado")

        return value


class DeviceResponse(DeviceCreate):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    last_seen: datetime | None = None
