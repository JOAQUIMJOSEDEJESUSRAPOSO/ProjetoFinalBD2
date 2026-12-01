import logging

from datetime import datetime, timezone, timedelta
from pymongo import ReturnDocument
from redis.exceptions import RedisError

from app.database import db
from app.redis_client import redis_client

logger = logging.getLogger(__name__)


LAST_SEEN_KEY = "devices:last_seen"
OFFLINE_TIMEOUT = 300

devices_collection = db["devices"]


def register_connectivity(device_id: str):
    try:
        redis_client.zadd(
            LAST_SEEN_KEY,
            {device_id: 0},
            nx=True
        )
    except RedisError:
        logger.warning(
            "Falha ao registrar dispositivo no Redis",
            exc_info=True
        )


def update_last_seen(device_id: str, timestamp: datetime | None = None):
    timestamp = timestamp or datetime.now(timezone.utc)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    else:
        timestamp = timestamp.astimezone(timezone.utc)

    updated_device = devices_collection.find_one_and_update(
        {"_id": device_id},
        {"$max": {"last_seen": timestamp}},
        projection={"last_seen": 1},
        return_document=ReturnDocument.AFTER,
    )

    if updated_device is None:
        return False

    latest_seen = updated_device.get("last_seen") or timestamp

    try:
        redis_client.zadd(
            LAST_SEEN_KEY,
            {device_id: latest_seen.timestamp()},
            gt=True
        )
    except RedisError:
        logger.warning(
            "Falha ao atualizar conectividade no Redis",
            exc_info=True
        )

    return True

def sync_connectivity():
    try:
        documents = devices_collection.find(
            {},
            {"_id": 1, "last_seen": 1}
        ).batch_size(500)

        with redis_client.pipeline(transaction=False) as pipe:
            for index, document in enumerate(documents, start=1):
                last_seen = document.get("last_seen")

                score = (
                    last_seen.timestamp()
                    if last_seen is not None
                    else 0
                )

                pipe.zadd(
                    LAST_SEEN_KEY,
                    {document["_id"]: score},
                    gt=True
                )

                if index % 500 == 0:
                    pipe.execute()

            pipe.execute()

    except RedisError:
        logger.warning(
            "Falha ao sincronizar MongoDB e Redis",
            exc_info=True
        )


def list_offline_devices(skip: int = 0, limit: int = 20):
    from datetime import timedelta

    cutoff = datetime.now(timezone.utc) - timedelta(
        seconds=OFFLINE_TIMEOUT
    )

    query = {
        "$or": [
            {"last_seen": None},
            {"last_seen": {"$lt": cutoff}}
        ]
    }

    documents = (
        devices_collection.find(query)
        .sort([("last_seen", 1), ("_id", 1)])
        .skip(skip)
        .limit(limit)
    )

    devices = []

    for document in documents:
        document["device_id"] = document.pop("_id")
        devices.append(document)

    return devices

def get_connectivity_summary():
    from datetime import timedelta

    cutoff = datetime.now(timezone.utc) - timedelta(
        seconds=OFFLINE_TIMEOUT
    )

    total = devices_collection.count_documents({})

    offline = devices_collection.count_documents({
        "$or": [
            {"last_seen": None},
            {"last_seen": {"$lt": cutoff}}
        ]
    })

    return {
        "total": total,
        "online": total - offline,
        "offline": offline,
        "offline_timeout_seconds": OFFLINE_TIMEOUT
    }

def get_cached_connectivity_summary():
    cutoff = datetime.now(timezone.utc).timestamp()
    cutoff -= OFFLINE_TIMEOUT

    try:
        with redis_client.pipeline(transaction=True) as pipe:
            pipe.zcard(LAST_SEEN_KEY)
            pipe.zcount(LAST_SEEN_KEY, "-inf", f"({cutoff}")
            total, offline = pipe.execute()

            if total == 0:
                result = get_connectivity_summary()
                result["source"] = "mongodb"
                return result

        return {
            "total": total,
            "online": total - offline,
            "offline": offline,
            "offline_timeout_seconds": OFFLINE_TIMEOUT,
            "source": "redis"
        }

    except RedisError:
        result = get_connectivity_summary()
        result["source"] = "mongodb"
        return result
