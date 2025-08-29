import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from config import settings
from worker.price_worker import price_worker


async def tick_job():
    try:
        await price_worker.run_tick()
    except Exception as e:
        logging.getLogger(__name__).error(f"tick_job error: {e}")


async def main() -> None:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        tick_job,
        'interval',
        seconds=settings.worker_tick_interval,
        id='market_tick',
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())


