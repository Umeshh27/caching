import asyncio
import logging
from fastapi import FastAPI
from src.config.config import Config
from src.cache.lru import LRUCache
from src.cache.redis_client import RedisClient
from src.services.oracle import OracleService

# Logger setup
logger = logging.getLogger("caching_service.api")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Multi-Layer Caching Service")

# Initialize custom L1 Cache and Oracle Service
lru_cache = LRUCache(capacity=Config.L1_CAPACITY)
oracle = OracleService()

# Initialize Redis L2 Cache with error handling
redis_client = None
try:
    redis_client = RedisClient()
except Exception as e:
    logger.error(f"Failed to initialize Redis client. Shared caching and locking will be disabled. Error: {e}")

# Global metrics dictionary
metrics = {
    "l1_hits": 0,
    "l2_hits": 0,
    "cache_misses": 0,
    "stampedes_prevented": 0,
    "l1_evictions": 0
}

@app.get("/data/{key}")
async def get_data(key: str, bypass_cache: bool = False):
    """
    Endpoint to retrieve data. Implements two-layer cache lookup, cache promotion,
    and distributed locking to prevent cache stampedes.
    """
    # Cache Bypass Mechanism
    if bypass_cache:
        logger.info(f"Bypassing cache for key: {key}")
        metrics["cache_misses"] += 1
        data = await oracle.fetch_from_oracle(key)
        
        # Update L2 and L1 caches with fresh data
        if redis_client:
            redis_client.put(key, data)
        lru_cache.put(key, data)
        
        return {
            "key": key,
            "data": data,
            "source": "oracle_bypass"
        }

    # 1. Query L1 cache
    l1_data = lru_cache.get(key)
    if l1_data is not None:
        metrics["l1_hits"] += 1
        logger.info(f"L1 hit for key: {key}")
        return {
            "key": key,
            "data": l1_data,
            "source": "l1"
        }

    # 2. Query L2 cache (Redis)
    if redis_client:
        l2_data = redis_client.get(key)
        if l2_data is not None:
            metrics["l2_hits"] += 1
            logger.info(f"L2 hit for key: {key}")
            # Promote to L1
            lru_cache.put(key, l2_data)
            return {
                "key": key,
                "data": l2_data,
                "source": "l2"
            }

    # 3. Cache Miss (both L1 and L2 missed)
    # Start distributed locking flow to prevent thundering herd / stampede
    retries = 0
    max_retries = int(Config.LOCK_TTL_MS / Config.LOCK_RETRY_INTERVAL_MS)  # 5000 / 100 = 50 retries

    while retries < max_retries:
        if redis_client:
            acquired = redis_client.acquire_lock(key)
        else:
            # If Redis is down, we fall back to a local/noop lock (essentially no lock)
            # to keep the app working in degraded mode, or we can just proceed.
            acquired = True

        if acquired:
            try:
                # This request won the lock. It counts as a cache miss requiring Oracle fetch.
                metrics["cache_misses"] += 1
                logger.info(f"Lock acquired for key: {key}. Fetching from Oracle...")
                
                data = await oracle.fetch_from_oracle(key)
                
                # Write back to L2 and L1
                if redis_client:
                    redis_client.put(key, data)
                lru_cache.put(key, data)
                
                return {
                    "key": key,
                    "data": data,
                    "source": "oracle"
                }
            finally:
                if redis_client:
                    redis_client.release_lock(key)
        else:
            # Blocked concurrent requests wait and retry
            logger.info(f"Lock held for key: {key}. Sleeping before rechecking...")
            await asyncio.sleep(Config.LOCK_RETRY_INTERVAL_MS / 1000.0)

            # Re-check L1
            l1_data = lru_cache.get(key)
            if l1_data is not None:
                metrics["stampedes_prevented"] += 1
                logger.info(f"Stampede prevented. Retrieved '{key}' from L1 cache after waiting.")
                return {
                    "key": key,
                    "data": l1_data,
                    "source": "l1_stampede"
                }

            # Re-check L2 (Redis)
            if redis_client:
                l2_data = redis_client.get(key)
                if l2_data is not None:
                    metrics["stampedes_prevented"] += 1
                    logger.info(f"Stampede prevented. Retrieved '{key}' from L2 cache after waiting.")
                    # Promote to L1
                    lru_cache.put(key, l2_data)
                    return {
                        "key": key,
                        "data": l2_data,
                        "source": "l2_stampede"
                    }

            retries += 1

    # Fallback if lock fails to clear or timeout occurs
    logger.warning(f"Lock retry timeout for key: {key}. Fetching directly from Oracle as fallback.")
    metrics["cache_misses"] += 1
    data = await oracle.fetch_from_oracle(key)
    if redis_client:
        redis_client.put(key, data)
    lru_cache.put(key, data)
    return {
        "key": key,
        "data": data,
        "source": "oracle_fallback"
    }

@app.get("/metrics")
def get_metrics():
    """
    Returns caching performance statistics.
    """
    # Sync L1 evictions and cache misses
    metrics["l1_evictions"] = lru_cache.l1_evictions
    metrics["cache_misses"] = oracle.execution_count
    return metrics
