import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

BOT_TOKEN = os.getenv("BOT_TOKEN")

HOST = os.getenv("HOST")
PORT = os.getenv("PORT")
RELOAD = os.getenv("RELOAD")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL")

# Worker controls
RUN_PRICE_WORKER = os.getenv("RUN_PRICE_WORKER", "0")
WORKER_TICK_INTERVAL = os.getenv("WORKER_TICK_INTERVAL", "10")
WORKER_BATCH_SIZE = os.getenv("WORKER_BATCH_SIZE", "1000")
WEBHOOK_EVERY_N_TICKS = os.getenv("WEBHOOK_EVERY_N_TICKS", "6")


class Settings(BaseSettings):
    database_url: str = DATABASE_URL
    bot_token: str = BOT_TOKEN
    host: str = HOST
    port: int = PORT
    reload: bool = RELOAD
    openai_api_key: str = OPENAI_API_KEY
    discord_webhook_url: str = DISCORD_WEBHOOK_URL
    run_price_worker: bool = RUN_PRICE_WORKER in ("1", "true", "True", "yes", "on")
    worker_tick_interval: int = int(WORKER_TICK_INTERVAL)
    worker_batch_size: int = int(WORKER_BATCH_SIZE)
    webhook_every_n_ticks: int = int(WEBHOOK_EVERY_N_TICKS)

settings = Settings()

