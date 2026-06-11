"""
Routes.py 
Redis caching strategy per endpoint:

  GET  /tasks/          → cache task lists per filter combo  (TTL 60s)
  GET  /tasks/{id}      → cache individual task by id        (TTL 120s)
  POST /tasks/          → invalidate all task list caches
  PATCH /tasks/{id}     → invalidate that task + all lists
  DELETE /tasks/{id}    → invalidate that task + all lists

SpaceX caching is handled inside spacex.py (TTL 300s).

Cache key format:
  task:id:{id}                    → single task
  task:list:{status}:{priority}:{linked}:{limit}:{offset}  → list query
  task:list:*                     → wildcard to wipe all list caches
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import Spacex as sx
from Cache import cache_get, cache_set, cache_delete
from Database import get_db
from Models import Task
from Schemas import TaskCreate, TaskUpdate, TaskOut, TaskListOut

# Cache TTLs (seconds)
TASK_TTL      = 120   # single task cached for 2 minutes
TASK_LIST_TTL = 60    # task lists cached for 1 minute


#  Cache key builders 
def _task_key(task_id: int) -> str:
    return f"task:id:{task_id}"


def _list_key(status, priority, linked_to_spacex, limit, offset) -> str:
    return f"task:list:{status}:{priority}:{linked_to_spacex}:{limit}:{offset}"


def _bust_task(task_id: int):
    """Remove a single task from cache and wipe all list caches."""
    cache_delete(_task_key(task_id))   # delete exact key
    cache_delete("task:list:*")        # wildcard — wipe every list snapshot


# Tasks Router  /tasks
tasks_router = APIRouter(prefix="/tasks", tags=["📋 Tasks"])


#  POST /tasks/ 
@tasks_router.post("/", response_model=TaskOut, status_code=201, summary="Create a new task")
async def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    """
    Create a mission task.

    - If **spacex_flight_no** is provided the API validates the flight exists
      and stores the mission name automatically.
    - After saving, all task-list caches are invalidated so the next
      `GET /tasks/` reflects the new row immediately.
    """
    spacex_mission = None

    if body.spacex_flight_no is not None:
        try:
            launch = await sx.get_launch(body.spacex_flight_no)
        except Exception:
            raise HTTPException(502, "Could not reach the SpaceX API — try again later")
        if launch is None:
            raise HTTPException(404, f"SpaceX flight #{body.spacex_flight_no} does not exist")
        spacex_mission = launch["mission_name"]

    task = Task(
        title            = body.title,
        description      = body.description,
        status           = body.status,
        priority         = body.priority,
        due_date         = body.due_date,
        spacex_flight_no = body.spacex_flight_no,
        spacex_mission   = spacex_mission,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # New task → wipe all list caches so they reflect the new row
    cache_delete("task:list:*")

    return task


#  GET /tasks/ 
@tasks_router.get("/", response_model=TaskListOut, summary="List all tasks")
def list_tasks(
    status:           Optional[str]  = Query(None, description="pending | in_progress | done"),
    priority:         Optional[str]  = Query(None, description="low | medium | high"),
    linked_to_spacex: Optional[bool] = Query(None, description="true = only tasks linked to SpaceX"),
    limit:            int            = Query(20, ge=1, le=200),
    offset:           int            = Query(0,  ge=0),
    db: Session = Depends(get_db),
):
    """
    List tasks with optional filters. Results are cached in Redis per unique
    filter combination for **60 seconds**. Any write (create/update/delete)
    immediately clears all list caches.
    """
    key = _list_key(status, priority, linked_to_spacex, limit, offset)

    #  1. Try Redis first 
    cached = cache_get(key)
    if cached is not None:
        return cached      # instant return — no DB hit

    # 2. Cache miss  query PostgreSQL
    query = db.query(Task)
    if status:
        query = query.filter(Task.status == status)
    if priority:
        query = query.filter(Task.priority == priority)
    if linked_to_spacex is True:
        query = query.filter(Task.spacex_flight_no.isnot(None))
    elif linked_to_spacex is False:
        query = query.filter(Task.spacex_flight_no.is_(None))

    total = query.count()
    tasks = query.order_by(Task.id).offset(offset).limit(limit).all()

    result = TaskListOut(total=total, limit=limit, offset=offset, results=tasks)

    # 3. Store in Redis for next time 
    cache_set(key, result.model_dump(mode="json"), ttl=TASK_LIST_TTL)

    return result


#  GET /tasks/{id} 
@tasks_router.get("/{task_id}", response_model=TaskOut, summary="Get a single task")
def get_task(task_id: int, db: Session = Depends(get_db)):
    """
    Returns one task. The result is cached in Redis for **120 seconds**.
    Any update or delete on this task immediately clears its cache entry.
    """
    key = _task_key(task_id)

    # 1. Try Redis 
    cached = cache_get(key)
    if cached is not None:
        return cached

    #  2. Cache miss → hit PostgreSQL
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, f"Task with id={task_id} was not found")

    # 3. Store in Redis 
    task_out = TaskOut.model_validate(task)
    cache_set(key, task_out.model_dump(mode="json"), ttl=TASK_TTL)

    return task


#  PATCH /tasks/{id} 
@tasks_router.patch("/{task_id}", response_model=TaskOut, summary="Partially update a task")
async def update_task(task_id: int, body: TaskUpdate, db: Session = Depends(get_db)):
    """
    Update only the fields you send.

    - New **spacex_flight_no** → validates flight, refreshes mission name
    - **spacex_flight_no: null** → unlinks the SpaceX mission
    - After saving, this task's cache entry + all list caches are cleared
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, f"Task with id={task_id} was not found")

    updates = body.model_dump(exclude_unset=True)

    # Handle SpaceX link change
    if "spacex_flight_no" in updates:
        flight_no = updates.pop("spacex_flight_no")
        if flight_no is None:
            task.spacex_flight_no = None
            task.spacex_mission   = None
        else:
            try:
                launch = await sx.get_launch(flight_no)
            except Exception:
                raise HTTPException(502, "Could not reach the SpaceX API")
            if launch is None:
                raise HTTPException(404, f"SpaceX flight #{flight_no} does not exist")
            task.spacex_flight_no = flight_no
            task.spacex_mission   = launch["mission_name"]

    for field, value in updates.items():
        setattr(task, field, value)

    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)

    # Invalidate stale cache for this task + all list snapshots
    _bust_task(task_id)

    return task


#  DELETE /tasks/{id}
@tasks_router.delete("/{task_id}", status_code=204, summary="Delete a task")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Permanently deletes a task. Clears the task's cache entry and all
    list caches so the deleted row disappears from future list responses.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, f"Task with id={task_id} was not found")

    db.delete(task)
    db.commit()

    # Remove from cache
    _bust_task(task_id)


#  GET /tasks/{id}/launch 
@tasks_router.get("/{task_id}/launch", summary="Live SpaceX launch for this task")
async def get_task_launch(task_id: int, db: Session = Depends(get_db)):
    """
    Fetches live SpaceX data for whichever mission is linked to this task.
    The SpaceX response is cached in Redis for 5 minutes (handled in spacex.py).
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, f"Task with id={task_id} was not found")
    if task.spacex_flight_no is None:
        raise HTTPException(409, "This task is not linked to any SpaceX launch")

    try:
        launch = await sx.get_launch(task.spacex_flight_no)
    except Exception:
        raise HTTPException(502, "Could not reach the SpaceX API")
    if launch is None:
        raise HTTPException(404, "The linked SpaceX launch could not be found")

    return launch



# SpaceX Router  /spacex

spacex_router = APIRouter(prefix="/spacex", tags=["🚀 SpaceX Launches"])


@spacex_router.get("/launches", summary="Browse all SpaceX launches")
async def list_launches(
    upcoming:   Optional[bool] = Query(None, description="true=upcoming, false=past"),
    success:    Optional[bool] = Query(None, description="true=successful only"),
    start_date: Optional[str]  = Query(None, description="Filter launches on or after this date (ISO-8601, e.g. 2020-01-01)"),
    end_date:   Optional[str]  = Query(None, description="Filter launches on or before this date (ISO-8601, e.g. 2020-12-31)"),
    limit:      int = Query(20, ge=1, le=100),
    offset:     int = Query(0,  ge=0),
):
    """
    Browse SpaceX launches. Results cached in Redis for 5 minutes per unique filter combination.

    - **start_date** / **end_date** — ISO-8601 date strings, e.g. `2020-01-01` or `2021-06-30T23:59:59Z`
    - **upcoming** — `true` for future launches, `false` for past
    - **success** — `true` to return only successful launches
    """
    try:
        launches = await sx.get_all_launches(
            limit=limit,
            offset=offset,
            upcoming=upcoming,
            success=success,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as e:
        raise HTTPException(502, f"SpaceX API error: {e}")
    return {"total": len(launches), "limit": limit, "offset": offset, "results": launches}


@spacex_router.get("/launches/latest", summary="Latest SpaceX launch")
async def latest_launch():
    """Cached in Redis for 5 minutes."""
    try:
        return await sx.get_latest_launch()
    except Exception as e:
        raise HTTPException(502, f"SpaceX API error: {e}")


@spacex_router.get("/launches/{flight_number}", summary="Single SpaceX launch by flight number")
async def single_launch(flight_number: int):
    """Cached in Redis individually per flight number for 5 minutes."""
    try:
        launch = await sx.get_launch(flight_number)
    except Exception as e:
        raise HTTPException(502, f"SpaceX API error: {e}")
    if launch is None:
        raise HTTPException(404, f"No SpaceX launch found with flight number {flight_number}")
    return launch


@spacex_router.post(
    "/launches/{flight_number}/auto-tasks",
    response_model=TaskListOut,
    status_code=201,
    summary="Auto-generate a mission task checklist for a SpaceX launch",
)
async def auto_generate_tasks(flight_number: int, db: Session = Depends(get_db)):
    """
    Instantly spins up a task board for any SpaceX launch.

    - **Upcoming launch** → 5 pre-launch preparation tasks
    - **Past launch** → 5 post-mission analysis tasks

    All tasks are linked to the launch, set to `pending`, and ready to track.
    Invalidates all task-list caches so `GET /tasks/` reflects them immediately.
    """
    try:
        launch = await sx.get_launch(flight_number)
    except Exception as e:
        raise HTTPException(502, f"SpaceX API error: {e}")
    if launch is None:
        raise HTTPException(404, f"No SpaceX launch found with flight number {flight_number}")

    mission  = launch["mission_name"]
    rocket   = launch.get("rocket") or "the rocket"
    upcoming = launch.get("upcoming", False)

    if upcoming:
        templates = [
            ("Pre-launch systems check",  f"Verify all systems are go for {mission} on {rocket}", "high"),
            ("Coordinate launch window",  f"Confirm and lock in the launch window for {mission}", "high"),
            ("Crew & payload briefing",   f"Brief mission specialists on {mission} objectives",   "medium"),
            ("Ground support readiness",  f"Confirm ground support teams are in position",         "medium"),
            ("Range safety review",       f"Final range safety sign-off before {rocket} launch",  "high"),
        ]
    else:
        templates = [
            ("Review telemetry data",      f"Analyse flight telemetry captured during {mission}", "high"),
            ("Inspect vehicle recovery",   f"Document {rocket} booster/fairing recovery status",  "high"),
            ("Payload deployment confirm", f"Confirm payload deployment success for {mission}",   "medium"),
            ("Post-flight anomaly report", f"Log any anomalies observed during {mission}",        "medium"),
            ("Mission debrief",            f"Compile and distribute full debrief for {mission}",  "low"),
        ]

    created = []
    for title, desc, priority in templates:
        task = Task(
            title=title,
            description=desc,
            priority=priority,
            status="pending",
            spacex_flight_no=flight_number,
            spacex_mission=mission,
        )
        db.add(task)
        created.append(task)

    db.commit()
    for t in created:
        db.refresh(t)

    cache_delete("task:list:*")

    return TaskListOut(total=len(created), limit=len(created), offset=0, results=created)