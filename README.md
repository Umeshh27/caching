# Multi-Layer Caching Service

A high-performance, two-layer caching service built with Python, FastAPI, and Redis. It is designed to protect a simulated slow database ("Oracle") from heavy load, implementing a custom L1 Least Recently Used (LRU) eviction policy and a shared L2 Redis cache, with distributed lock-based protection against cache stampedes ("thundering herd" problem).

---

## Key Features

1. **Two-Layer Cache Architecture**:
   - **L1 Cache (In-Memory / Local)**: An O(1) in-memory LRU cache built from scratch using a Hash Map and a Doubly Linked List. Features thread-safe operations.
   - **L2 Cache (Distributed / Shared)**: A Redis instance that acts as a shared cache layer for multiple app instances, configured with a 30-second TTL.
2. **Cache Stampede Protection**:
   - Implements Redis-based distributed locking via `SET lock:{key} true NX PX 5000`.
   - Concurrent requests for missing cache keys wait and retry periodically (every 100ms) rather than hitting the database simultaneously.
3. **Metrics Tracking**:
   - Exposes `/metrics` endpoint with counters for L1 Hits, L2 Hits, Cache Misses, Stampedes Prevented, and L1 Evictions.
4. **Cache Bypass**:
   - Allows forcing direct Oracle database queries using `?bypass_cache=true` which updates the caches write-through.

---

## Directory Structure

```text
project-root/
  src/
    api/             # Route handlers and API controller
      app.py
    cache/           # Caching layers
      lru.py         # Custom O(1) LRU Cache
      redis_client.py# Redis interface & distributed locking
    services/        # Business logic & Oracle simulation
      oracle.py
    config/          # Environment variable loading & configuration
      config.py
  tests/             # Automated test scripts
    test_caching.py
  docker-compose.yml # Container orchestration
  Dockerfile         # Application containerization
  .env.example       # Environment variables template
  README.md          # Documentation
```

---

## How it Works

### 1. Custom O(1) LRU Cache (L1)
Standard library caches were skipped to build a manual LRU from first principles. By mapping keys in a dictionary to nodes in a Doubly Linked List:
- **Lookups (get)**: Retrieve node from the dictionary, move node to the head of the Doubly Linked List. Running in $O(1)$.
- **Insertions (put)**: Create node, insert at the head, check size, and evict the node immediately before the tail if size exceeding capacity. Running in $O(1)$.

### 2. Cache Stampede Protection
When multiple concurrent requests experience a cache miss:
1. The first request successfully executes `SET lock:{key} true NX PX 5000` in Redis and acquires the exclusive lock.
2. Subsequent concurrent requests fail to acquire the lock and enter a retry loop, sleeping for 100ms before checking the cache again.
3. Once the lock holder fetches data from the Oracle and populates L1/L2 caches, waiting requests detect the cached data, increment `stampedes_prevented`, and return the data without hitting the Oracle.

---

## Getting Started

### Prerequisites
- Docker & Docker Compose installed.

### Setup and Running
1. Clone this repository.
2. Start the services:
   ```bash
   docker-compose up --build
   ```
3. The API will be available at `http://localhost:8080`.

---

## API Endpoints

### 1. Get Data
Retrieves data for a given key, routing through the L1/L2 caches and locking mechanisms.
* **Method**: `GET`
* **Path**: `/data/{key}`
* **Query Parameters**:
  - `bypass_cache=true` (Optional): Bypasses all cache checks and lock mechanics, fetches directly from Oracle, updates caches, and returns.
* **Example**:
  ```bash
  curl http://localhost:8080/data/my_key
  ```

### 2. Get Metrics
Retrieves caching performance metrics.
* **Method**: `GET`
* **Path**: `/metrics`
* **Response Format**: `application/json`
* **Example Response**:
  ```json
  {
    "l1_hits": 142,
    "l2_hits": 56,
    "cache_misses": 12,
    "stampedes_prevented": 89,
    "l1_evictions": 45
  }
  ```

---

## Running Tests

### Automated Tests
Run tests inside the application container:
```bash
docker-compose exec app python -m unittest discover -s tests -p "test_caching.py"
```

### Manual Verification (Cache Stampede / Concurrency Test)
To verify cache stampede protection, run multiple concurrent curl commands:
```bash
# Fire 10 concurrent requests for the same missing key
for i in {1..10}; do
  curl -s "http://localhost:8080/data/test_key_1" &
done
wait

# Retrieve metrics to inspect results
curl -s "http://localhost:8080/metrics"
```
**Expected Output**:
- The Oracle database execution count (in logs) should increase by `1`.
- `/metrics` should output:
  - `cache_misses`: 1
  - `stampedes_prevented`: 9
