import asyncio
import time
from db import reminders_collection

from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from emailer import send_email


SECONDS_PER_DAY = 24 * 60 * 60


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
    while True:
        print("Checking for reminders to notify...")
        now_epoch = int(time.time())*1000
        print(
            f"Current time: {datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} and Current epoch: {now_epoch}")

        query = {
            "next_notification_at": {"$lte": now_epoch},
            "status": "active"
        }

        # reminders = reminders_collection.find(query)
        # count = await reminders_collection.count_documents(query)
        # print(f"Reminders to notify: {count}")
        # async for reminder in reminders:
        #     print(f"Reminder triggered: {reminder['title']}")

        #     await process_reminder(reminder)

        #     print(f"Reminder processed: {reminder['title']}")

        while True:
            reminder = await reminders_collection.find_one_and_update(
                {
                    "next_notification_at": {"$lte": now_epoch},
                    "status": "active"
                },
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
                print(f"Error processing reminder '{reminder['title']}': {e}")
                # Reset reminder back to active so it can be retried
                await reminders_collection.update_one(
                    {"_id": reminder["_id"]},
                    {"$set": {"status": "failed", "updated_at": int(
                        datetime.now(timezone.utc).timestamp() * 1000)}}
                )

        print("Reminder check complete. Sleeping for 60 seconds...")
        await asyncio.sleep(60)
