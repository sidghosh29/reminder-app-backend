import asyncio
import os
import time
from db import reminders_collection

from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from emailer import send_email


UNLOCK_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""
SECONDS_PER_DAY = 24 * 60 * 60
LOCK_KEY = "reminder_worker_lock"
LOCK_TTL = 120  # seconds


def get_next_due_date_ms(recurrence: str, current_due_date_ms: int) -> int:
    current_dt = datetime.fromtimestamp(
        current_due_date_ms / 1000, tz=timezone.utc)

    if recurrence == "daily":
        next_dt = current_dt + relativedelta(days=1)
    elif recurrence == "weekly":
        next_dt = current_dt + relativedelta(weeks=1)
    elif recurrence == "monthly":
        next_dt = current_dt + relativedelta(months=1)
    elif recurrence == "yearly":
        next_dt = current_dt + relativedelta(years=1)
    else:
        return None

    return int(next_dt.timestamp() * 1000)


async def process_reminder(app, reminder):
    recurrence = reminder.get("recurrence")
    if recurrence not in [None, "daily", "weekly", "monthly", "yearly"]:
        recurrence = None
    current_due_date_ms = reminder["due_date"]
    print(f"Processing reminder: {reminder['title']}")
    if recurrence is None:
        print("No recurrence. Notifying and marking as complete")
        await send_email(app, reminder["email"], f"Reminder: {reminder['title']}", reminder.get("description", ""))
        await reminders_collection.update_one(
            {"_id": reminder["_id"]},
            {
                "$set": {
                    "status": "complete",
                    "updated_at": int(datetime.now(tz=timezone.utc).timestamp()*1000)
                }
            }
        )
    else:
        next_due_date_ms = get_next_due_date_ms(
            recurrence, current_due_date_ms)
        await send_email(app, reminder["email"], f"Reminder: {reminder['title']}", reminder.get("description", ""))
        await reminders_collection.update_one(
            {"_id": reminder["_id"]},
            {"$set": {"status": "active",
                      "due_date": next_due_date_ms,
                      "next_notification_at": next_due_date_ms - SECONDS_PER_DAY*1000,
                      "updated_at": int(datetime.now(tz=timezone.utc).timestamp()*1000)
                      }}
        )


async def reminder_loop(app):

    worker_id = str(os.getpid())
    while True:
        lock_acquired = await app.state.redis_client.set(
            LOCK_KEY,
            worker_id,
            ex=LOCK_TTL,
            nx=True
        )
        print(f"Lock acquired object value: {lock_acquired}")

        if lock_acquired:
            try:
                print(f"Worker {worker_id} acquired lock")
                print("Checking for reminders to notify...")

                while True:
                    now_epoch = int(time.time())*1000
                    query = {
                        "next_notification_at": {"$lte": now_epoch},
                        "status": "active"}

                    reminder = await reminders_collection.find_one_and_update(
                        query,
                        {
                            "$set": {
                                "status": "processing",
                                "updated_at": int(datetime.now(timezone.utc).timestamp() * 1000)
                            }
                        }
                    )

                    if reminder is None:
                        break  # nothing left to process

                    print(f"Reminder claimed: {reminder['title']}")

                    try:
                        await process_reminder(app, reminder)
                        print(f"Reminder processed: {reminder['title']}")
                    except Exception as e:
                        print(
                            f"Error processing reminder '{reminder['title']}': {e}")
                        # Reset reminder back to active so it can be retried
                        await reminders_collection.update_one(
                            {"_id": reminder["_id"]},
                            {"$set": {"status": "failed", "updated_at": int(
                                datetime.now(timezone.utc).timestamp() * 1000)}}
                        )

            except Exception as e:
                print(f"Error in reminder loop: {e}")
            finally:
                print(f"Worker {worker_id} releasing lock")
                # if await app.state.redis_client.get(LOCK_KEY) == str(worker_id):
                #     await app.state.redis_client.delete(LOCK_KEY)
                await app.state.redis_client.eval(
                    UNLOCK_SCRIPT,
                    1,
                    LOCK_KEY,
                    worker_id
                )

        else:
            print(f"Worker {worker_id} failed to acquire lock")
            await asyncio.sleep(5)
            continue

        # Sleep happens outside lock to ensure that even if a worker fails, the system continues to function
        print("Reminder check complete. Sleeping for 60 seconds...")
        await asyncio.sleep(60)
