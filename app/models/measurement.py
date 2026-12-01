from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


class MeasurementCreate(BaseModel):
    timestamp: datetime
    temperature: float
    energy_consumption: float = Field(ge=0)
    status: str

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)


class MeasurementResponse(BaseModel):
    id: str
    device_id: str
    timestamp: datetime
    temperature: float
    energy_consumption: float
    status: str


class MeasurementPage(BaseModel):
    items: list[MeasurementResponse]
    next_cursor: str | None = None
