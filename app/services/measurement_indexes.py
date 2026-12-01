from pymongo import ASCENDING, DESCENDING

from app.database import db


measurements_collection = db["measurements"]


def create_measurement_indexes() -> None:
    measurements_collection.create_index(
        [
            ("device_id", ASCENDING),
            ("timestamp", DESCENDING),
            ("_id", DESCENDING),
        ],
        name="idx_measurements_device_timestamp",
    )
