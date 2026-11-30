import os
from redis import Redis

REDIS_URL = os.getenv(
    "REDIS_URL", "redis://redis:6379/0"
)

redis_client = Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5
)
