from db import reminders_collection
import os
import asyncio
from fastapi import FastAPI
from models import ReminderCreate
from reminder_worker import reminder_loop
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
import httpx
import redis.asyncio as redis


SECONDS_PER_DAY = 24 * 60 * 60

API_PREFIX = f"/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=10)
    app.state.redis_client = redis.from_url(
        os.getenv("REDIS_URL"), decode_responses=True)
    task = asyncio.create_task(reminder_loop(app))

    yield

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("Reminder loop cancelled")  # This is expected!
    await app.state.http_client.aclose()
    await app.state.redis_client.close()

app = FastAPI(lifespan=lifespan)


@app.get(f"{API_PREFIX}/health")
async def health_check():
    return {"status": "healthy"}


@app.post(f"{API_PREFIX}/reminders")
async def create_reminder(reminder: ReminderCreate):

    next_notification_epoch = reminder.due_date - SECONDS_PER_DAY*1000
    created_at = int(datetime.now(tz=timezone.utc).timestamp()*1000)
    document = {
        "title": reminder.title,
        "description": reminder.description,
        "due_date": reminder.due_date,
        "email": reminder.email,
        "recurrence": reminder.recurrence,
        "status": "active",
        "next_notification_at": next_notification_epoch,
        "created_at": created_at,
        "updated_at": created_at
    }

    result = await reminders_collection.insert_one(document)

    return {"id": str(result.inserted_id)}
