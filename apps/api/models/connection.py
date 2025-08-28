
from sqlalchemy import create_engine
from config import settings
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = settings.database_url


engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass