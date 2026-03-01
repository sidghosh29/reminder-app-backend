from pymongo import AsyncMongoClient
import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL")

client = AsyncMongoClient(MONGO_URL)
db = client.family_reminder

reminders_collection = db.reminders
