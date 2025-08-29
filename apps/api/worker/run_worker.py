import asyncio
import logging
import os
from config import settings
from worker.price_worker import price_worker


async def main():
    price_worker.is_running = True
    await price_worker.price_update_cycle()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())


