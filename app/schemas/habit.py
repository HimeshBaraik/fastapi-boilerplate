from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class HabitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    kind: Literal["measurable", "task"] = "measurable"
    unit: str | None = Field(default=None, max_length=24)
    target: float | None = Field(default=None, gt=0)
    frequency: Literal["daily", "weekly", "alternate", "custom", "once"] = "daily"
    schedule_days: list[int] = Field(default_factory=list, max_length=31)
    scheduled_date: date | None = None
    color: str = Field(default="#b7ee72", pattern=r"^#[0-9a-fA-F]{6}$")

    @model_validator(mode="after")
    def check_type(self):
        if self.kind == "measurable" and not self.unit:
            raise ValueError("A measurable habit needs a unit")
        if self.frequency == "custom" and any(day < 1 or day > 31 for day in self.schedule_days):
            raise ValueError("Custom schedule days must be between 1 and 31")
        if self.frequency != "custom" and any(day < 0 or day > 6 for day in self.schedule_days):
            raise ValueError("Weekly schedule days must be between 0 and 6")
        if self.frequency == "once" and self.scheduled_date is None:
            raise ValueError("A one-off task needs a planned date")
        return self


class HabitUpdate(HabitCreate):
    archived: bool = False


class EntryWrite(BaseModel):
    date: date
    value: float | None = Field(default=None, ge=0)
    completed: bool = False
    note: str | None = Field(default=None, max_length=1000)


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    habit_id: UUID
    date: date
    value: float | None
    completed: bool
    note: str | None


class WorkoutSetInput(BaseModel):
    set_number: int = Field(ge=1, le=50)
    reps: int = Field(ge=0, le=1000)
    weight: float | None = Field(default=None, ge=0, le=10000)
    weight_unit: Literal["kg", "lb"] = "kg"


class WorkoutLog(BaseModel):
    date: date
    sets: list[WorkoutSetInput] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_set_numbers(self):
        numbers = [item.set_number for item in self.sets]
        if len(numbers) != len(set(numbers)):
            raise ValueError("Set numbers must be unique")
        return self
