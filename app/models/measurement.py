from datetime import datetime

from pydantic import BaseModel, Field


class MeasurementCreate(BaseModel):
    timestamp: datetime
    temperature: float
    energy_consumption: float = Field(ge=0)
    status: str
    