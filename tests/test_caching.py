import unittest
import asyncio
import time
from src.cache.lru import LRUCache
from src.services.oracle import OracleService
from src.config.config import Config

# Mock Redis Client to test concurrency and locking logic in isolation
class MockRedisClient:
    def __init__(self):
        self.store = {}
        self.locks = set()

    def get(self, key: str) -> str:
        return self.store.get(key)

    def put(self, key: str, value: str, ttl: int = 30):
        self.store[key] = value

    def acquire_lock(self, key: str, lock_ttl_ms: int = 5000) -> bool:
        if key in self.locks:
            return False
        self.locks.add(key)
        return True

    def release_lock(self, key: str):
        self.locks.discard(key)

class TestLRUCache(unittest.TestCase):
    def test_lru_eviction(self):
        # Create LRU cache with capacity 3
        cache = LRUCache(capacity=3)
        
        # Put 3 items
        cache.put("A", "valA")
        cache.put("B", "valB")
        cache.put("C", "valC")
        
        # Check all exist (getting them updates their recency status)
        self.assertEqual(cache.get("A"), "valA") # MRU becomes A, order: A -> C -> B
        self.assertEqual(cache.get("B"), "valB") # MRU becomes B, order: B -> A -> C
        self.assertEqual(cache.get("C"), "valC") # MRU becomes C, order: C -> B -> A
        self.assertEqual(cache.l1_evictions, 0)
        
        # Put D: Capacity exceeded. "A" is the least recently used, so it must be evicted.
        cache.put("D", "valD")
        self.assertEqual(cache.l1_evictions, 1)
        self.assertIsNone(cache.get("A")) # A was evicted
        self.assertEqual(cache.get("B"), "valB")
        self.assertEqual(cache.get("C"), "valC")
        self.assertEqual(cache.get("D"), "valD")

        # Now access B. MRU becomes B, order: B -> D -> C.
        cache.get("B")
        # Put E: Evicts C (least recently used).
        cache.put("E", "valE")
        self.assertEqual(cache.l1_evictions, 2)
        self.assertIsNone(cache.get("C")) # C was evicted
        self.assertEqual(cache.get("B"), "valB")
        self.assertEqual(cache.get("D"), "valD")
        self.assertEqual(cache.get("E"), "valE")

class TestOracleService(unittest.IsolatedAsyncioTestCase):
    async def test_oracle_delay_and_payload(self):
        oracle = OracleService()
        self.assertEqual(oracle.execution_count, 0)
        
        start_time = time.time()
        data = await oracle.fetch_from_oracle("my_key")
        elapsed = time.time() - start_time
        
        self.assertEqual(data, "Simulated_Data_Payload_For_my_key")
        # Ensure it sleeps for approximately 2 seconds
        self.assertGreaterEqual(elapsed, 1.95)
        self.assertEqual(oracle.execution_count, 1)

class TestAPIConcurrencyAndCaching(unittest.IsolatedAsyncioTestCase):
    async def test_stampede_protection(self):
        # We will import the route handler and patch the services
        from src.api.app import get_data, lru_cache, oracle, metrics
        import src.api.app as app_module

        # Reset state and inject mock redis client
        app_module.redis_client = MockRedisClient()
        app_module.lru_cache = LRUCache(capacity=5)
        app_module.oracle = OracleService()
        
        # Reset metrics
        for key in metrics:
            metrics[key] = 0

        # Fire 10 concurrent requests for the same missing key
        tasks = [get_data("stampede_key") for _ in range(10)]
        
        start_time = time.time()
        responses = await asyncio.gather(*tasks)
        elapsed = time.time() - start_time

        # Since the Oracle sleep is 2.0s and they run concurrently, total time should be ~2.0s
        self.assertLess(elapsed, 2.5)

        # All 10 requests must receive the correct data
        for resp in responses:
            self.assertEqual(resp["data"], "Simulated_Data_Payload_For_stampede_key")

        # The Oracle should have been hit EXACTLY once
        self.assertEqual(app_module.oracle.execution_count, 1)

        # Metrics verification:
        # 1 request gets lock, fetches from Oracle -> 1 cache_miss
        # 9 requests fail lock, sleep, get data from cache -> 9 stampedes_prevented
        self.assertEqual(metrics["cache_misses"], 1)
        self.assertEqual(metrics["stampedes_prevented"], 9)
        self.assertEqual(metrics["l1_hits"], 0)
        self.assertEqual(metrics["l2_hits"], 0)

        # Now make a subsequent request: it should hit L1 immediately
        resp_subsequent = await get_data("stampede_key")
        self.assertEqual(resp_subsequent["source"], "l1")
        self.assertEqual(metrics["l1_hits"], 1)

        # Clear L1 to test promotion from L2
        app_module.lru_cache = LRUCache(capacity=5)
        resp_l2 = await get_data("stampede_key")
        self.assertEqual(resp_l2["source"], "l2")
        self.assertEqual(metrics["l2_hits"], 1)
        
        # The key should be promoted back to L1
        resp_l1_again = await get_data("stampede_key")
        self.assertEqual(resp_l1_again["source"], "l1")
        self.assertEqual(metrics["l1_hits"], 2)

    async def test_cache_bypass(self):
        from src.api.app import get_data, metrics
        import src.api.app as app_module

        # Reset state
        app_module.redis_client = MockRedisClient()
        app_module.lru_cache = LRUCache(capacity=5)
        app_module.oracle = OracleService()
        for key in metrics:
            metrics[key] = 0

        # Query with bypass_cache=True
        resp = await get_data("bypass_key", bypass_cache=True)
        self.assertEqual(resp["source"], "oracle_bypass")
        self.assertEqual(app_module.oracle.execution_count, 1)
        self.assertEqual(metrics["cache_misses"], 1)

        # A normal query should now hit L1
        resp_normal = await get_data("bypass_key")
        self.assertEqual(resp_normal["source"], "l1")
        self.assertEqual(metrics["l1_hits"], 1)
