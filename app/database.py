import os
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI", "mongodb://mongodb:27017"
)

MONGO_DB = os.getenv("MONGO_DB", "smartcampus")

mongo_client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000,
    tz_aware=True
)

db = mongo_client[MONGO_DB]
