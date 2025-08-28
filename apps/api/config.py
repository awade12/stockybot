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


class Settings(BaseSettings):
    database_url: str = DATABASE_URL
    bot_token: str = BOT_TOKEN
    host: str = HOST
    port: int = PORT
    reload: bool = RELOAD
    openai_api_key: str = OPENAI_API_KEY

settings = Settings()

