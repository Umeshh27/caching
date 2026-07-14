import asyncio
import logging

logger = logging.getLogger("caching_service.oracle")

class OracleService:
    """Simulates a slow backend database or API."""
    def __init__(self):
        self.execution_count = 0

    async def fetch_from_oracle(self, key: str) -> str:
        """Simulates fetching data from database with an artificial 2.0-second delay."""
        logger.info(f"Oracle fetching data for key: {key}")
        self.execution_count += 1
        
        # Artificial delay of exactly 2.0 seconds
        await asyncio.sleep(2.0)
        
        # Return deterministic payload
        return f"Simulated_Data_Payload_For_{key}"
