from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

PlanName = Literal["Pro", "Max", "Enterprise"]


def check_local_minute(value: datetime) -> datetime:
    """Booking times are local times to the minute: no timezone offset, no seconds."""
    if value.tzinfo is not None:
        raise ValueError("times must be local, without a timezone offset")
    if value.second or value.microsecond:
        raise ValueError("times must be whole minutes, without seconds")
    return value


class ClientIn(BaseModel):
    name: str
    plan: PlanName
    seats: int
    contact_email: str | None = None


class TierChange(BaseModel):
    plan: PlanName


class BookingIn(BaseModel):
    client_id: int
    hero: str
    mission: str
    start: datetime
    end: datetime

    @field_validator("start", "end")
    @classmethod
    def local_minute(cls, value: datetime) -> datetime:
        return check_local_minute(value)

    @model_validator(mode="after")
    def end_after_start(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self
