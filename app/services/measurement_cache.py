import json
import logging
from datetime import datetime, timezone

from redis.exceptions import RedisError

from app.redis_client import redis_client
from app.services.measurement_service import normalize_utc, serialize_measurement


logger = logging.getLogger(__name__)

LATEST_MEASUREMENT_KEY_PREFIX = "measurement:latest:"
LATEST_MEASUREMENT_TTL_SECONDS = 3600

UPDATE_LATEST_IF_NEWER_SCRIPT = """
local current = redis.call('GET', KEYS[1])
if current then
    local ok, decoded = pcall(cjson.decode, current)
    if ok and decoded['timestamp'] and decoded['id'] then
        local current_timestamp = decoded['timestamp']
        local current_id = decoded['id']
        if current_timestamp > ARGV[1]
            or (current_timestamp == ARGV[1] and current_id >= ARGV[2]) then
            return 0
        end
    end
end

redis.call('SET', KEYS[1], ARGV[3], 'EX', tonumber(ARGV[4]))
return 1
"""


def latest_measurement_key(device_id: str) -> str:
    return f"{LATEST_MEASUREMENT_KEY_PREFIX}{device_id}"


def _timestamp_string(value: datetime) -> str:
    return normalize_utc(value).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def cache_latest_measurement(measurement: dict) -> None:
    measurement = dict(measurement)
    measurement["timestamp"] = normalize_utc(measurement["timestamp"])
    timestamp_string = _timestamp_string(measurement["timestamp"])
    cached_value = {
        **measurement,
        "timestamp": timestamp_string,
    }

    try:
        redis_client.eval(
            UPDATE_LATEST_IF_NEWER_SCRIPT,
            1,
            latest_measurement_key(measurement["device_id"]),
            timestamp_string,
            measurement["id"],
            json.dumps(cached_value, separators=(",", ":")),
            LATEST_MEASUREMENT_TTL_SECONDS,
        )
    except RedisError:
        logger.warning(
            "Falha ao atualizar o cache da última medição",
            exc_info=True,
        )


def _decode_cached_measurement(value: str, device_id: str) -> dict:
    cached = json.loads(value)
    if not isinstance(cached, dict):
        raise ValueError("Cache de medição inválido")
    if cached.get("device_id") != device_id:
        raise ValueError("Cache pertence a outro dispositivo")

    cached["timestamp"] = normalize_utc(
        datetime.fromisoformat(cached["timestamp"].replace("Z", "+00:00"))
    )
    required_fields = {
        "id",
        "device_id",
        "timestamp",
        "temperature",
        "energy_consumption",
        "status",
    }
    if not required_fields.issubset(cached):
        raise ValueError("Cache de medição incompleto")

    return cached


def get_latest_measurement(
    device_id: str,
    measurements_collection,
) -> dict | None:
    key = latest_measurement_key(device_id)
    try:
        cached_value = redis_client.get(key)
    except RedisError:
        logger.warning(
            "Falha ao consultar o cache da última medição",
            exc_info=True,
        )
        cached_value = None

    if cached_value is not None:
        try:
            return _decode_cached_measurement(cached_value, device_id)
        except (
            AttributeError,
            json.JSONDecodeError,
            TypeError,
            ValueError,
            KeyError,
        ):
            logger.warning("Cache de última medição inválido para %s", device_id)

    document = measurements_collection.find_one(
        {"device_id": device_id},
        sort=[("timestamp", -1), ("_id", -1)],
    )
    if document is None:
        return None

    measurement = serialize_measurement(document)
    cache_latest_measurement(measurement)
    return measurement
