import json
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.models.measurement import MeasurementCreate
from app.routes import measurement_queries
from app.routes import measurements as measurement_routes
from app.services import connectivity_service, measurement_cache
from app.services import measurement_indexes, measurement_ingest, measurement_service
from scripts import seed_measurements as measurement_seed


class FakeCursor:
    def __init__(self, documents):
        self.documents = list(documents)

    def sort(self, sort_fields):
        for field, direction in reversed(sort_fields):
            self.documents.sort(
                key=lambda document: (
                    str(document[field])
                    if isinstance(document[field], ObjectId)
                    else document[field]
                ),
                reverse=direction == -1,
            )
        return self

    def limit(self, amount):
        self.documents = self.documents[:amount]
        return self

    def __iter__(self):
        return iter(self.documents)


class FakeCollection:
    def __init__(self):
        self.documents = []
        self.indexes = []
        self.find_one_calls = 0

    def insert_one(self, document):
        saved = deepcopy(document)
        saved.setdefault("_id", ObjectId())
        self.documents.append(saved)
        return SimpleNamespace(inserted_id=saved["_id"])

    def create_index(self, fields, name):
        self.indexes.append((fields, name))
        return name

    def update_one(self, query, update, upsert=False):
        if any(document.get("_id") == query["_id"] for document in self.documents):
            return SimpleNamespace(upserted_id=None)

        if upsert:
            self.documents.append(deepcopy(update["$setOnInsert"]))
            return SimpleNamespace(upserted_id=query["_id"])

        return SimpleNamespace(upserted_id=None)

    def find(self, query):
        return FakeCursor(
            document
            for document in self.documents
            if self._matches(document, query)
        )

    def find_one(self, query, sort=None):
        self.find_one_calls += 1
        cursor = FakeCursor(
            document
            for document in self.documents
            if self._matches(document, query)
        )
        if sort:
            cursor.sort(sort)
        return deepcopy(cursor.documents[0]) if cursor.documents else None

    @classmethod
    def _matches(cls, document, query):
        for field, expected in query.items():
            if field == "$or":
                if not any(cls._matches(document, item) for item in expected):
                    return False
                continue

            actual = document.get(field)
            if isinstance(expected, dict):
                for operator, value in expected.items():
                    if operator == "$gte" and not actual >= value:
                        return False
                    if operator == "$lte" and not actual <= value:
                        return False
                    if operator == "$lt" and not actual < value:
                        return False
            elif actual != expected:
                return False

        return True


class FakeDeviceCollection:
    def __init__(self):
        self.documents = {}

    def add(self, device_id, last_seen=None):
        self.documents[device_id] = {
            "_id": device_id,
            "last_seen": last_seen,
        }

    def find_one_and_update(
        self,
        query,
        update,
        projection=None,
        return_document=None,
    ):
        device = self.documents.get(query["_id"])
        if device is None:
            return None

        timestamp = update["$max"]["last_seen"]
        if device["last_seen"] is None or timestamp > device["last_seen"]:
            device["last_seen"] = timestamp

        return deepcopy(device)


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.ttls = {}
        self.sorted_sets = {}
        self.fail_get = False

    def get(self, key):
        if self.fail_get:
            raise RedisError("Redis unavailable")
        return self.values.get(key)

    def eval(self, script, key_count, key, timestamp, measurement_id, value, ttl):
        current_value = self.values.get(key)
        if current_value is not None:
            current = json.loads(current_value)
            if current["timestamp"] > timestamp or (
                current["timestamp"] == timestamp
                and current["id"] >= measurement_id
            ):
                return 0

        self.values[key] = value
        self.ttls[key] = int(ttl)
        return 1

    def zadd(self, key, mapping, nx=False, gt=False):
        members = self.sorted_sets.setdefault(key, {})
        for member, score in mapping.items():
            current_score = members.get(member)
            if nx and current_score is not None:
                continue
            if gt and current_score is not None and score <= current_score:
                continue
            members[member] = score


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        self.measurements = FakeCollection()
        self.devices = FakeDeviceCollection()
        self.redis = FakeRedis()
        self.patches = [
            patch.object(
                measurement_service,
                "measurements_collection",
                self.measurements,
            ),
            patch.object(
                measurement_queries,
                "measurements_collection",
                self.measurements,
            ),
            patch.object(
                measurement_ingest,
                "measurements_collection",
                self.measurements,
            ),
            patch.object(
                measurement_indexes,
                "measurements_collection",
                self.measurements,
            ),
            patch.object(
                measurement_cache,
                "redis_client",
                self.redis,
            ),
            patch.object(
                connectivity_service,
                "devices_collection",
                self.devices,
            ),
            patch.object(
                connectivity_service,
                "redis_client",
                self.redis,
            ),
        ]
        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

    @staticmethod
    def sample(timestamp, temperature=22.0):
        return MeasurementCreate(
            timestamp=timestamp,
            temperature=temperature,
            energy_consumption=0.2,
            status="normal",
        )

    def add_document(self, measurement_id, device_id, timestamp, temperature):
        self.measurements.documents.append(
            {
                "_id": ObjectId(measurement_id),
                "device_id": device_id,
                "timestamp": timestamp,
                "temperature": temperature,
                "energy_consumption": 0.2,
                "status": "normal",
            }
        )

    def test_post_stores_utc_and_returns_text_id(self):
        timestamp = datetime.fromisoformat("2026-11-30T10:00:00-03:00")
        response = measurement_routes.register_measurement(
            "sensor-001", self.sample(timestamp)
        )

        self.assertIsInstance(response["id"], str)
        self.assertEqual(response["device_id"], "sensor-001")
        self.assertEqual(
            self.measurements.documents[0]["timestamp"],
            datetime(2026, 11, 30, 13, 0, tzinfo=timezone.utc),
        )

    def test_interval_query_is_inclusive_and_descending(self):
        start = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
        end = datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)
        self.add_document("66a000000000000000000001", "sensor-001", start, 20)
        self.add_document("66a000000000000000000002", "sensor-001", end, 22)
        self.add_document(
            "66a000000000000000000003",
            "sensor-001",
            datetime(2026, 11, 30, 11, 1, tzinfo=timezone.utc),
            23,
        )

        page = measurement_queries.get_device_measurements(
            "sensor-001", limit=20, start=start, end=end, cursor=None
        )

        self.assertEqual([item["temperature"] for item in page["items"]], [22, 20])
        self.assertIsNone(page["next_cursor"])

    def test_cursor_paginates_ties_by_id_without_duplicates(self):
        earlier = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
        latest = datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)
        self.add_document("66a000000000000000000001", "sensor-001", earlier, 20)
        self.add_document("66a000000000000000000002", "sensor-001", latest, 21)
        self.add_document("66a000000000000000000003", "sensor-001", latest, 22)

        first_page = measurement_service.list_measurements("sensor-001", 2)
        second_page = measurement_service.list_measurements(
            "sensor-001", 2, cursor=first_page["next_cursor"]
        )

        self.assertEqual(
            [item["id"] for item in first_page["items"]],
            ["66a000000000000000000003", "66a000000000000000000002"],
        )
        self.assertEqual(
            [item["id"] for item in second_page["items"]],
            ["66a000000000000000000001"],
        )
        self.assertIsNone(second_page["next_cursor"])

    def test_invalid_interval_and_page_limit_are_rejected(self):
        with self.assertRaises(HTTPException) as invalid_range:
            measurement_queries.get_device_measurements(
                "sensor-001",
                limit=20,
                start=datetime(2026, 11, 30, 11, tzinfo=timezone.utc),
                end=datetime(2026, 11, 30, 10, tzinfo=timezone.utc),
                cursor=None,
            )
        self.assertEqual(invalid_range.exception.status_code, 422)

        with self.assertRaises(HTTPException) as invalid_limit:
            measurement_queries.get_device_measurements(
                "sensor-001", limit=101, cursor=None
            )
        self.assertEqual(invalid_limit.exception.status_code, 422)

    def test_index_uses_device_timestamp_and_id_sort(self):
        measurement_indexes.create_measurement_indexes()

        self.assertEqual(
            self.measurements.indexes,
            [
                (
                    [("device_id", 1), ("timestamp", -1), ("_id", -1)],
                    "idx_measurements_device_timestamp",
                )
            ],
        )

    def test_latest_cache_falls_back_to_mongo_and_sets_ttl(self):
        timestamp = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
        self.add_document(
            "66a000000000000000000001", "sensor-001", timestamp, 22.0
        )

        latest = measurement_cache.get_latest_measurement(
            "sensor-001", self.measurements
        )
        calls_after_fallback = self.measurements.find_one_calls
        cached_latest = measurement_cache.get_latest_measurement(
            "sensor-001", self.measurements
        )

        self.assertEqual(latest["id"], "66a000000000000000000001")
        self.assertEqual(cached_latest["id"], latest["id"])
        self.assertEqual(self.measurements.find_one_calls, calls_after_fallback)
        self.assertEqual(
            self.redis.ttls[
                measurement_cache.latest_measurement_key("sensor-001")
            ],
            measurement_cache.LATEST_MEASUREMENT_TTL_SECONDS,
        )

    def test_redis_failure_uses_mongo_fallback(self):
        self.add_document(
            "66a000000000000000000001",
            "sensor-001",
            datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
            22.0,
        )
        self.redis.fail_get = True

        latest = measurement_cache.get_latest_measurement(
            "sensor-001", self.measurements
        )

        self.assertEqual(latest["temperature"], 22.0)

    def test_device_without_measurements_returns_empty_page_and_404_latest(self):
        page = measurement_service.list_measurements("empty-device", 20)
        self.assertEqual(page, {"items": [], "next_cursor": None})

        with self.assertRaises(HTTPException) as missing:
            measurement_queries.get_latest_device_measurement("empty-device")
        self.assertEqual(missing.exception.status_code, 404)

    def test_seed_is_idempotent(self):
        seed_collection = FakeCollection()
        with patch.object(
            measurement_seed,
            "db",
            {"measurements": seed_collection},
        ):
            first_insert_count = measurement_seed.seed_measurements()
            second_insert_count = measurement_seed.seed_measurements()

        self.assertEqual(first_insert_count, 2)
        self.assertEqual(second_insert_count, 0)
        self.assertEqual(len(seed_collection.documents), 2)

    def test_fastapi_registers_measurement_routes(self):
        from app.main import app

        paths = set(app.openapi()["paths"])
        self.assertIn("/devices/{device_id}/measurements", paths)
        self.assertIn("/devices/{device_id}/measurements/latest", paths)

    def test_late_measurement_keeps_history_cache_and_last_seen_newest(self):
        device_id = "sensor-001"
        latest_timestamp = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
        old_timestamp = datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)
        self.devices.add(device_id)

        measurement_routes.register_measurement(
            device_id, self.sample(latest_timestamp, temperature=24.0)
        )
        measurement_routes.register_measurement(
            device_id, self.sample(old_timestamp, temperature=20.0)
        )

        cached = json.loads(
            self.redis.values[
                measurement_cache.latest_measurement_key(device_id)
            ]
        )
        self.assertEqual(len(self.measurements.documents), 2)
        self.assertEqual(cached["timestamp"], "2026-11-30T12:00:00.000000Z")
        self.assertEqual(self.devices.documents[device_id]["last_seen"], latest_timestamp)
        self.assertEqual(
            self.redis.sorted_sets[connectivity_service.LAST_SEEN_KEY][device_id],
            latest_timestamp.timestamp(),
        )

    def test_old_measurement_cannot_backfill_an_older_connectivity_score(self):
        device_id = "sensor-001"
        latest_timestamp = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
        old_timestamp = datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)
        self.devices.add(device_id, last_seen=latest_timestamp)

        updated = connectivity_service.update_last_seen(device_id, old_timestamp)

        self.assertTrue(updated)
        self.assertEqual(
            self.redis.sorted_sets[connectivity_service.LAST_SEEN_KEY][device_id],
            latest_timestamp.timestamp(),
        )


if __name__ == "__main__":
    unittest.main()
