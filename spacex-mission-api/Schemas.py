"""
Schemas.py

Pydantic schemas define:
  - What JSON the API ACCEPTS  (request body shape + validation)
  - What JSON the API RETURNS  (response shape)
We have three schemas:
  TaskCreate  - used when creating a new task  (POST /tasks/)
  TaskUpdate  - used when updating a task      (PATCH /tasks/{id})
  TaskOut     - used in responses              (what the client sees)
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator

# Allowed values — validated in TaskCreate and TaskUpdate
VALID_STATUSES   = {"pending", "in_progress", "done"}
VALID_PRIORITIES = {"low", "medium", "high"}


#  CREATE schema 
class TaskCreate(BaseModel):
    """
    Shape of the JSON body when creating a task.
    FastAPI automatically validates this before your route runs.
    If validation fails, FastAPI returns a 422 with clear error messages.
    """

    title: str = Field(
        ...,                         # ... means required (no default)
        min_length=1,
        max_length=200,
        description="Short name for the task",
        examples=["Review launch telemetry"],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Longer details about the task",
    )
    status: str = Field(
        default="pending",
        description="pending | in_progress | done",
    )
    priority: str = Field(
        default="medium",
        description="low | medium | high",
    )
    due_date: Optional[str] = Field(
        default=None,
        description="Optional deadline in ISO 8601 format e.g. 2024-12-01",
    )
    spacex_flight_no: Optional[int] = Field(
        default=None,
        description="Link this task to a SpaceX launch by its flight number",
        examples=[89],
    )

    #  Custom validators 
    @field_validator("status")
    @classmethod
    def validate_status(cls, v):
        if v not in VALID_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(VALID_STATUSES)}")
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v):
        if v not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of: {', '.join(VALID_PRIORITIES)}")
        return v


#  UPDATE schema 
class TaskUpdate(BaseModel):
    """
    Shape of the JSON body when updating a task (PATCH).
    ALL fields are optional — only send what you want to change.

    Example: {"status": "done"}  ← only updates status, leaves everything else
    """

    title:            Optional[str] = Field(default=None, min_length=1, max_length=200)
    description:      Optional[str] = Field(default=None, max_length=1000)
    status:           Optional[str] = None
    priority:         Optional[str] = None
    due_date:         Optional[str] = None
    spacex_flight_no: Optional[int] = None   # set to null to unlink

    @field_validator("status")
    @classmethod
    def validate_status(cls, v):
        if v is not None and v not in VALID_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(VALID_STATUSES)}")
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v):
        if v is not None and v not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of: {', '.join(VALID_PRIORITIES)}")
        return v


#  RESPONSE schema 
class TaskOut(BaseModel):
    """
    What the API returns to the client.
    Maps from the SQLAlchemy Task model - JSON response.
    `from_attributes = True` allows Pydantic to read SQLAlchemy model
    attributes directly (instead of only dict input).
    """

    id:               int
    title:            str
    description:      Optional[str]
    status:           str
    priority:         str
    due_date:         Optional[str]
    spacex_flight_no: Optional[int]
    spacex_mission:   Optional[str]
    created_at:       datetime
    updated_at:       datetime

    model_config = {"from_attributes": True}  # enables ORM mode


#  LIST response wrapper 
class TaskListOut(BaseModel):
    """Wraps a list of tasks with pagination metadata."""
    total:   int
    limit:   int
    offset:  int
    results: list[TaskOut]