from sqlalchemy import Column, Integer, String, DateTime, Float, Boolean
from sqlalchemy.sql import func
from ..connection import Base


class User(Base):
    __tablename__ = "discord_users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    discord_id = Column(String, unique=True, nullable=False, index=True)
    username = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=True)
    avatar_url = Column(String, nullable=True)
    balance = Column(Float, default=100000.0, nullable=False)  # Starting balance for trading
    portfolio_value = Column(Float, default=0.0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False) # goes inactive if no buy or sell for 30 days
    margin_enabled = Column(Boolean, default=False, nullable=False)
    margin_limit = Column(Float, default=0.0, nullable=False)
    loan_balance = Column(Float, default=0.0, nullable=False)
    interest_rate_apy = Column(Float, default=0.12, nullable=False)
    last_interest_accrual = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
