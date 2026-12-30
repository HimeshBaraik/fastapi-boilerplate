"""Habit and task tracking endpoints, scoped to the authenticated user."""

from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.models.habit import Habit, HabitEntry, WorkoutSet
from app.models.user import User
from app.schemas.habit import EntryWrite, HabitCreate, HabitUpdate, WorkoutLog
from app.utils.responses import success_response

router = APIRouter(prefix="/habits", tags=["Habits"])

EXERCISES = (
    "Push Ups", "Decline Push ups", "Pull Ups", "Chin Ups", "Shoulder press",
    "Lateral raises", "Dead Hangs", "Bulgerian split squat", "Farmer carry",
    "Calves Raises", "Running", "Rear Delt fly", "Incline DUmbell press",
    "Squats", "Wall sit", "Tuck front lever raises",
)


def habit_data(h: Habit) -> dict:
    return {"id": str(h.id), "name": h.name, "description": h.description, "kind": h.kind,
            "is_exercise": h.is_exercise,
            "unit": h.unit, "target": float(h.target) if h.target is not None else None,
            "frequency": h.frequency, "schedule_days": h.schedule_days, "color": h.color,
            "scheduled_date": h.scheduled_date.isoformat() if h.scheduled_date else None,
            "archived": h.archived, "created_at": h.created_at.isoformat() if h.created_at else None}


def entry_data(e: HabitEntry) -> dict:
    return {"id": str(e.id), "habit_id": str(e.habit_id), "date": e.entry_date.isoformat(),
            "value": float(e.value) if e.value is not None else None,
            "completed": e.completed, "note": e.note}


async def owned_habit(db: AsyncSession, user_id: UUID, habit_id: UUID) -> Habit:
    habit = await db.scalar(select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id))
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    return habit


async def owned_exercise(db: AsyncSession, user_id: UUID, exercise_id: UUID) -> Habit:
    exercise = await db.scalar(select(Habit).where(
        Habit.id == exercise_id, Habit.user_id == user_id, Habit.is_exercise.is_(True),
    ))
    if exercise is None:
        raise HTTPException(status_code=404, detail="Exercise not found")
    return exercise


@router.get("/exercises")
async def list_exercises(request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    exercises = (await db.scalars(select(Habit).where(
        Habit.user_id == user.id, Habit.is_exercise.is_(True), Habit.archived.is_(False),
    ).order_by(Habit.created_at))).all()
    existing = {exercise.name.casefold() for exercise in exercises}
    for name in EXERCISES:
        if name.casefold() not in existing:
            exercise = Habit(
                user_id=user.id, name=name, kind="measurable", unit="reps",
                frequency="daily", schedule_days=[], color="#b7ee72", is_exercise=True,
            )
            db.add(exercise)
            exercises.append(exercise)
    await db.commit()
    for exercise in exercises:
        if exercise.created_at is None:
            await db.refresh(exercise)
    return success_response(request, "Exercises retrieved", [habit_data(exercise) for exercise in exercises])


@router.get("")
async def list_habits(request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habits = (await db.scalars(select(Habit).where(Habit.user_id == user.id, Habit.is_exercise.is_(False)).order_by(Habit.created_at))).all()
    return success_response(request, "Habits retrieved", [habit_data(h) for h in habits])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_habit(payload: HabitCreate, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habit = Habit(user_id=user.id, **payload.model_dump())
    db.add(habit)
    await db.commit()
    await db.refresh(habit)
    return success_response(request, "Habit created", habit_data(habit), status.HTTP_201_CREATED)


@router.put("/{habit_id}")
async def update_habit(habit_id: UUID, payload: HabitUpdate, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habit = await owned_habit(db, user.id, habit_id)
    for key, value in payload.model_dump().items():
        setattr(habit, key, value)
    await db.commit()
    await db.refresh(habit)
    return success_response(request, "Habit updated", habit_data(habit))


@router.delete("/{habit_id}")
async def delete_habit(habit_id: UUID, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habit = await owned_habit(db, user.id, habit_id)
    await db.delete(habit)
    await db.commit()
    return success_response(request, "Habit deleted")


@router.put("/{habit_id}/entries")
async def write_entry(habit_id: UUID, payload: EntryWrite, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habit = await owned_habit(db, user.id, habit_id)
    entry = await db.scalar(select(HabitEntry).where(HabitEntry.habit_id == habit.id, HabitEntry.entry_date == payload.date))
    if entry is None:
        entry = HabitEntry(habit_id=habit.id, user_id=user.id, entry_date=payload.date)
        db.add(entry)
    entry.value = payload.value
    entry.completed = payload.completed or (payload.value is not None and habit.kind == "measurable")
    entry.note = payload.note
    await db.commit()
    await db.refresh(entry)
    return success_response(request, "Entry saved", entry_data(entry))


@router.put("/{habit_id}/workouts")
async def save_workout(habit_id: UUID, payload: WorkoutLog, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    exercise = await owned_exercise(db, user.id, habit_id)
    existing = (await db.scalars(select(WorkoutSet).where(WorkoutSet.user_id == user.id, WorkoutSet.exercise_id == habit_id, WorkoutSet.performed_on == payload.date))).all()
    for row in existing:
        await db.delete(row)
    rows = [WorkoutSet(user_id=user.id, exercise_id=habit_id, performed_on=payload.date, **item.model_dump()) for item in payload.sets]
    db.add_all(rows)
    await db.commit()
    return success_response(request, "Workout saved", {"exercise_id": str(habit_id), "date": payload.date.isoformat(), "sets": [workout_set_data(row) for row in rows]})


def workout_set_data(row: WorkoutSet) -> dict:
    return {"id": str(row.id), "exercise_id": str(row.exercise_id), "date": row.performed_on.isoformat(), "set_number": row.set_number, "reps": row.reps, "weight": float(row.weight) if row.weight is not None else None, "weight_unit": row.weight_unit}


@router.get("/{habit_id}/workouts")
async def workout_history(habit_id: UUID, request: Request, start: date = Query(), end: date = Query(), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    exercise = await owned_exercise(db, user.id, habit_id)
    if end < start or (end - start).days > 366:
        raise HTTPException(status_code=422, detail="Choose a date range of up to 367 days")
    rows = (await db.scalars(select(WorkoutSet).where(WorkoutSet.user_id == user.id, WorkoutSet.exercise_id == habit_id, WorkoutSet.performed_on.between(start, end)).order_by(WorkoutSet.performed_on, WorkoutSet.set_number))).all()
    return success_response(request, "Workout history retrieved", {"exercise": habit_data(exercise), "sets": [workout_set_data(row) for row in rows]})


@router.get("/calendar")
async def calendar(request: Request, start: date = Query(), end: date = Query(), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if end < start or (end - start).days > 93:
        raise HTTPException(status_code=422, detail="Choose a date range of up to 94 days")
    habits = (await db.scalars(select(Habit).where(Habit.user_id == user.id, Habit.archived.is_(False), Habit.is_exercise.is_(False)))).all()
    entries = (await db.scalars(select(HabitEntry).where(HabitEntry.user_id == user.id, HabitEntry.entry_date.between(start, end)))).all()
    return success_response(request, "Calendar retrieved", {"habits": [habit_data(h) for h in habits], "entries": [entry_data(e) for e in entries]})


@router.get("/analytics")
async def analytics(request: Request, start: date = Query(), end: date = Query(), habit_ids: list[UUID] | None = Query(default=None), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if end < start or (end - start).days > 366:
        raise HTTPException(status_code=422, detail="Choose a date range of up to 367 days")
    query = select(Habit).where(Habit.user_id == user.id, Habit.archived.is_(False), Habit.is_exercise.is_(False))
    if habit_ids:
        query = query.where(Habit.id.in_(habit_ids))
    habits = (await db.scalars(query)).all()
    entries_query = select(HabitEntry).where(HabitEntry.user_id == user.id, HabitEntry.entry_date.between(start, end))
    if habit_ids:
        entries_query = entries_query.where(HabitEntry.habit_id.in_(habit_ids))
    entries = (await db.scalars(entries_query)).all()
    series = []
    for habit in habits:
        values = [entry_data(e) for e in entries if e.habit_id == habit.id]
        series.append({**habit_data(habit), "entries": sorted(values, key=lambda x: x["date"]),
                       "total": round(sum((x["value"] or 0) for x in values), 3),
                       "completed_days": sum(1 for x in values if x["completed"])})
    due_count = 0
    cursor = start
    while cursor <= end:
        for habit in habits:
            due_count += int(
                habit.frequency == "daily"
                or (habit.frequency == "weekly" and cursor.weekday() in (habit.schedule_days or []))
                or (habit.frequency == "custom" and cursor.day in (habit.schedule_days or []))
                or (habit.frequency == "alternate" and (cursor - (habit.created_at.date() if habit.created_at else cursor)).days % 2 == 0)
                or (habit.frequency == "once" and habit.scheduled_date == cursor)
            )
        cursor += timedelta(days=1)
    completed = sum(1 for e in entries if e.completed)
    return success_response(request, "Analytics retrieved", {"start": start.isoformat(), "end": end.isoformat(),
        "habits": series, "summary": {"completed": completed, "scheduled": due_count, "completion_rate": round(completed / max(due_count, 1), 3), "active_habits": len(habits)}})


@router.get("/overview")
async def overview(request: Request, on: date = Query(default_factory=date.today), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    habits = (await db.scalars(select(Habit).where(Habit.user_id == user.id, Habit.archived.is_(False), Habit.is_exercise.is_(False)))).all()
    entries = (await db.scalars(select(HabitEntry).where(HabitEntry.user_id == user.id, HabitEntry.entry_date == on))).all()
    done = {e.habit_id: e for e in entries}
    due = [h for h in habits if h.frequency == "daily"
           or (h.frequency == "weekly" and on.weekday() in (h.schedule_days or []))
           or (h.frequency == "custom" and on.day in (h.schedule_days or []))
           or (h.frequency == "alternate" and (on - (h.created_at.date() if h.created_at else on)).days % 2 == 0)
           or (h.frequency == "once" and h.scheduled_date == on)]
    today = [{**habit_data(h), "entry": entry_data(done[h.id]) if h.id in done else None} for h in due]
    weekly_start = on - timedelta(days=6)
    weekly = (await db.scalars(select(HabitEntry).where(HabitEntry.user_id == user.id, HabitEntry.entry_date.between(weekly_start, on)))).all()
    completed = sum(1 for e in weekly if e.completed)
    history_start = on - timedelta(days=365)
    history = (await db.scalars(select(HabitEntry).where(HabitEntry.user_id == user.id, HabitEntry.completed.is_(True), HabitEntry.entry_date.between(history_start, on)))).all()
    completed_dates = {entry.entry_date for entry in history}
    streak = 0
    cursor = on if on in completed_dates else on - timedelta(days=1)
    while cursor in completed_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return success_response(request, "Overview retrieved", {"date": on.isoformat(), "today": today,
        "stats": {"due_today": len(due), "completed_today": sum(1 for h in due if h.id in done and done[h.id].completed),
                  "weekly_completed": completed, "streak": streak, "completion_rate": round(completed / max(len(habits) * 7, 1), 2)}})
