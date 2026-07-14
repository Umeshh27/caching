import redis
import logging
from src.config.config import Config

logger = logging.getLogger("caching_service.redis")
logging.basicConfig(level=logging.INFO)

class RedisClient:
    """Shared L2 cache layer wrapper around the Redis client."""
    def __init__(self):
        self.url = Config.REDIS_URL
        self.client = redis.Redis.from_url(self.url, decode_responses=True)
        self.verify_connection()

    def verify_connection(self):
        """Pings Redis to verify connectivity, logging warning if unreachable."""
        try:
            self.client.ping()
            logger.info("Connected to Redis L2 Cache successfully.")
        except redis.ConnectionError as e:
            logger.warning(f"Redis server is unreachable at {self.url} on startup (will retry on operations). Details: {e}")

    def get(self, key: str) -> str:
        """Retrieve key's value from Redis."""
        try:
            return self.client.get(key)
        except Exception as e:
            logger.error(f"Error fetching key '{key}' from Redis: {e}")
            return None

    def put(self, key: str, value: str, ttl: int = Config.L2_TTL):
        """Write key-value pair to Redis with a TTL."""
        try:
            self.client.setex(key, ttl, value)
        except Exception as e:
            logger.error(f"Error writing key '{key}' to Redis: {e}")

    def acquire_lock(self, key: str, lock_ttl_ms: int = Config.LOCK_TTL_MS) -> bool:
        """
        Attempt to acquire an exclusive distributed lock for the key.
        Uses: SET lock:{key} true NX PX 5000
        """
        lock_key = f"lock:{key}"
        try:
            # px is milliseconds expiry, nx is only set if not exists
            result = self.client.set(lock_key, "true", px=lock_ttl_ms, nx=True)
            return bool(result)
        except Exception as e:
            logger.error(f"Error acquiring lock for key '{key}': {e}")
            return False

    def release_lock(self, key: str):
        """Release the distributed lock for the key."""
        lock_key = f"lock:{key}"
        try:
            self.client.delete(lock_key)
        except Exception as e:
            logger.error(f"Error releasing lock for key '{key}': {e}")
