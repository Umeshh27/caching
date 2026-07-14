import os

class Config:
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    L1_CAPACITY = int(os.getenv("L1_CAPACITY", "100"))
    L2_TTL = int(os.getenv("L2_TTL", "30"))
    LOCK_TTL_MS = int(os.getenv("LOCK_TTL_MS", "5000"))
    LOCK_RETRY_INTERVAL_MS = int(os.getenv("LOCK_RETRY_INTERVAL_MS", "100"))
