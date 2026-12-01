import base64
import binascii
import json
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException
from pymongo import DESCENDING

from app.database import db


measurements_collection = db["measurements"]


def normalize_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _timestamp_string(value: datetime | None) -> str | None:
    if value is None:
        return None

    return normalize_utc(value).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def serialize_measurement(document: dict) -> dict:
    measurement = dict(document)
    measurement["id"] = str(measurement.pop("_id"))
    measurement["timestamp"] = normalize_utc(measurement["timestamp"])
    return measurement


def _encode_cursor(
    document: dict,
    device_id: str,
    start: datetime | None,
    end: datetime | None,
) -> str:
    payload = {
        "device_id": device_id,
        "timestamp": _timestamp_string(document["timestamp"]),
        "id": str(document["_id"]),
        "start": _timestamp_string(start),
        "end": _timestamp_string(end),
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    )
    return encoded.decode("ascii").rstrip("=")


def _decode_cursor(
    cursor: str,
    device_id: str,
    start: datetime | None,
    end: datetime | None,
) -> tuple[datetime, ObjectId]:
    try:
        padded_cursor = cursor + ("=" * (-len(cursor) % 4))
        payload = json.loads(
            base64.urlsafe_b64decode(padded_cursor).decode("utf-8")
        )
        if not isinstance(payload, dict):
            raise ValueError("Invalid cursor payload")
        if (
            payload.get("device_id") != device_id
            or payload.get("start") != _timestamp_string(start)
            or payload.get("end") != _timestamp_string(end)
        ):
            raise ValueError("Cursor does not match the query")

        timestamp = datetime.fromisoformat(
            payload["timestamp"].replace("Z", "+00:00")
        )
        measurement_id = ObjectId(payload["id"])
        return normalize_utc(timestamp), measurement_id
    except (
        binascii.Error,
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError,
    ) as error:
        raise HTTPException(
            status_code=400,
            detail="Cursor inválido ou incompatível com a consulta",
        ) from error


def list_measurements(
    device_id: str,
    limit: int,
    start: datetime | None = None,
    end: datetime | None = None,
    cursor: str | None = None,
) -> dict:
    start = normalize_utc(start) if start is not None else None
    end = normalize_utc(end) if end is not None else None

    query = {"device_id": device_id}
    if start is not None and end is not None:
        query["timestamp"] = {"$gte": start, "$lte": end}

    if cursor:
        cursor_timestamp, cursor_id = _decode_cursor(
            cursor, device_id, start, end
        )
        query["$or"] = [
            {"timestamp": {"$lt": cursor_timestamp}},
            {
                "timestamp": cursor_timestamp,
                "_id": {"$lt": cursor_id},
            },
        ]

    documents = list(
        measurements_collection.find(query)
        .sort([("timestamp", DESCENDING), ("_id", DESCENDING)])
        .limit(limit + 1)
    )
    has_more = len(documents) > limit
    page_documents = documents[:limit]

    next_cursor = None
    if has_more and page_documents:
        next_cursor = _encode_cursor(
            page_documents[-1], device_id, start, end
        )

    return {
        "items": [serialize_measurement(item) for item in page_documents],
        "next_cursor": next_cursor,
    }


def get_latest_measurement_from_mongo(device_id: str) -> dict | None:
    document = measurements_collection.find_one(
        {"device_id": device_id},
        sort=[("timestamp", DESCENDING), ("_id", DESCENDING)],
    )
    return serialize_measurement(document) if document is not None else None
