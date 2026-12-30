# Habit tracking API

All tracker routes require the usual `Authorization: Bearer <access_token>` header. Data is scoped to the signed-in user.

## Activities and schedules

`POST /api/v1/habits` creates an activity. `kind` is `measurable` or `task`. Measurable activities store a numeric `value`, a `unit` (for example `reps`, `kg`, or `litres`) and an optional numeric `target`. One-off tasks use `frequency: "once"` and a `scheduled_date`.

Recurring habits support `daily`, `weekly`, `alternate`, and `custom`. Weekly `schedule_days` use weekday numbers with Monday as 0 and Sunday as 6. Custom schedules use month dates from 1 through 31. Alternate schedules start on the habit's creation date.

The collection supports `GET /api/v1/habits`, `PUT /api/v1/habits/{habit_id}`, and `DELETE /api/v1/habits/{habit_id}`. Entry writes are upserts by habit and date:

```json
{
  "date": "2026-12-30",
  "value": 24,
  "completed": true,
  "note": "Optional note"
}
```

Use `PUT /api/v1/habits/{habit_id}/entries` to save the entry. Task entries can omit `value` and use `completed` as their green/red outcome.

## Dashboard data

- `GET /api/v1/habits/overview?on=YYYY-MM-DD` returns activities due that day and summary counts.
- `GET /api/v1/habits/calendar?start=YYYY-MM-DD&end=YYYY-MM-DD` returns active activities and entries for up to 94 days.
- `GET /api/v1/habits/analytics?start=YYYY-MM-DD&end=YYYY-MM-DD&habit_ids=<uuid>` returns per-activity numeric totals, daily entries, completion counts, and scheduled completion rate for a range up to 367 days. `habit_ids` can be repeated to compare a selection.

The migration `41b62b97a0c1` creates the habit and entry tables. Apply it with `alembic upgrade head` before using these routes.
