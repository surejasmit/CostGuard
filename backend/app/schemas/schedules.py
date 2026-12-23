import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.scan_schedule import ScheduleCadence


class UpsertScheduleRequest(BaseModel):
    aws_account_id: uuid.UUID
    cadence: ScheduleCadence = ScheduleCadence.DAILY
    hour_utc: int = Field(default=2, ge=0, le=23)
    day_of_week: str | None = Field(default=None, pattern="^(MON|TUE|WED|THU|FRI|SAT|SUN)$")
    regions: list[str] | None = Field(default=None, max_length=50)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_weekly_day(self) -> "UpsertScheduleRequest":
        if self.cadence == ScheduleCadence.WEEKLY and not self.day_of_week:
            self.day_of_week = "MON"
        if self.cadence == ScheduleCadence.DAILY:
            self.day_of_week = None
        return self


class UpdateScheduleRequest(BaseModel):
    cadence: ScheduleCadence | None = None
    hour_utc: int | None = Field(default=None, ge=0, le=23)
    day_of_week: str | None = Field(default=None, pattern="^(MON|TUE|WED|THU|FRI|SAT|SUN)$")
    regions: list[str] | None = Field(default=None, max_length=50)
    enabled: bool | None = None


class ScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    aws_account_id: uuid.UUID
    cadence: ScheduleCadence
    hour_utc: int
    day_of_week: str | None
    cron_expression: str
    regions: list[str] | None
    enabled: bool
    eventbridge_schedule_name: str
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime
