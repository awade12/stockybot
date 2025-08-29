from sqlalchemy import Column, Integer, Float, DateTime
from sqlalchemy.sql import func
from ..connection import Base


class GlobalFund(Base):
    __tablename__ = "global_fund"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    cash_balance = Column(Float, nullable=False, default=1_000_000_000.0)
    total_loans_outstanding = Column(Float, nullable=False, default=0.0)
    fees_collected = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


