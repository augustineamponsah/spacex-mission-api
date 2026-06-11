"""
models.py
─────────
SQLAlchemy models = Python classes that map to PostgreSQL tables.

Each class attribute = one column in the table.
SQLAlchemy reads these and creates (or checks) the table structure
in PostgreSQL when the app starts.

Table created: `tasks`
"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime
from Database import Base


class Task(Base):
    """
    Represents a single mission task row in PostgreSQL.

    Columns:
      id              → auto-incrementing primary key (PostgreSQL SERIAL)
      title           → short task name (required, max 200 chars)
      description     → longer explanation (optional)
      status          → workflow state: pending | in_progress | done
      priority        → importance level: low | medium | high
      due_date        → optional deadline stored as a string (ISO 8601)
      spacex_flight_no → optional link to a SpaceX launch flight number
      spacex_mission  → cached SpaceX mission name (so we don't re-fetch it)
      created_at      → timestamp when the task was created (auto-set)
      updated_at      → timestamp of last update (auto-set, auto-updated)
    """

    __tablename__ = "tasks"   # name of the table in PostgreSQL

    # ── Primary key ──────────────────────────────────────────────────────
    id = Column(
        Integer,
        primary_key=True,
        index=True,          # PostgreSQL index for fast lookups by id
        autoincrement=True,
    )

    # ── Core fields ──────────────────────────────────────────────────────
    title = Column(
        String(200),
        nullable=False,      # required — cannot be NULL in PostgreSQL
        index=True,          # index for fast title searches
    )

    description = Column(
        Text,
        nullable=True,       # optional
    )

    status = Column(
        String(20),
        nullable=False,
        default="pending",   # default value if not provided
    )

    priority = Column(
        String(10),
        nullable=False,
        default="medium",
    )

    due_date = Column(
        String(50),          # stored as ISO 8601 string e.g. "2024-12-01"
        nullable=True,
    )

    # ── SpaceX integration ────────────────────────────────────────────────
    spacex_flight_no = Column(
        Integer,
        nullable=True,
        index=True,          # index because we filter tasks by this often
    )

    spacex_mission = Column(
        String(200),
        nullable=True,       # auto-filled when spacex_flight_no is set
    )

    # ── Timestamps ────────────────────────────────────────────────────────
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),  # set once on creation
        nullable=False,
    )

    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),  # set on creation...
        onupdate=lambda: datetime.now(timezone.utc), # ...and on every update
        nullable=False,
    )