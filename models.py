from pydantic import BaseModel
# from datetime import datetime
from typing import Optional, Literal


class ReminderCreate(BaseModel):
    title: str
    description: Optional[str] = None
    due_date: int
    email: str
    recurrence: Optional[Literal["daily",
                                 "weekly", "monthly", "yearly"]] = None
