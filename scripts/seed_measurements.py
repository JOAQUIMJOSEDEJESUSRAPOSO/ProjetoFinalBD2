from datetime import datetime, timezone

from bson import ObjectId

from app.database import db


SAMPLE_MEASUREMENTS = [
    {
        "_id": ObjectId("66a000000000000000000001"),
        "device_id": "sensor-demo-001",
        "timestamp": datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
        "temperature": 22.4,
        "energy_consumption": 0.18,
        "status": "normal",
    },
    {
        "_id": ObjectId("66a000000000000000000002"),
        "device_id": "sensor-demo-001",
        "timestamp": datetime(2026, 11, 30, 10, 5, tzinfo=timezone.utc),
        "temperature": 22.7,
        "energy_consumption": 0.21,
        "status": "normal",
    },
]


def seed_measurements() -> int:
    collection = db["measurements"]
    inserted = 0

    for measurement in SAMPLE_MEASUREMENTS:
        result = collection.update_one(
            {"_id": measurement["_id"]},
            {"$setOnInsert": measurement},
            upsert=True,
        )
        inserted += result.upserted_id is not None

    return inserted


if __name__ == "__main__":
    print(f"Medições de exemplo inseridas: {seed_measurements()}")
