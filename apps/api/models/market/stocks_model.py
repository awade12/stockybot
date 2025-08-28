from sqlalchemy import Column, Integer, String, DateTime, Float, Boolean, Enum
from sqlalchemy.sql import func
from ..connection import Base
import enum

class Sector(enum.Enum):
    TECH = "tech"
    ENERGY = "energy"
    FINANCE = "finance"
    HEALTHCARE = "healthcare"
    CONSUMER = "consumer"
    INDUSTRIAL = "industrial"
    MATERIALS = "materials"
    UTILITIES = "utilities"
    MEME = "meme"

class VolatilityRegime(enum.Enum):
    CALM = "calm"
    NORMAL = "normal"
    TURBULENT = "turbulent"

class LiquidityTier(enum.Enum):
    BLUE_CHIP = "blue_chip"
    MID = "mid"
    MEME = "meme"

class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    sector = Column(Enum(Sector), nullable=False)

    # Price data
    current_price = Column(Float, nullable=False)
    previous_close = Column(Float, nullable=False, default=0.0)
    daily_high = Column(Float, nullable=False, default=0.0)
    daily_low = Column(Float, nullable=False, default=0.0)
    open_price = Column(Float, nullable=False, default=0.0)

    # Market data
    market_cap = Column(Float, nullable=False, default=0.0)
    volume = Column(Integer, nullable=False, default=0)
    liquidity_tier = Column(Enum(LiquidityTier), nullable=False, default=LiquidityTier.MID)
    liquidity_score = Column(Float, nullable=False, default=1.0)

    # Simulation data
    volatility_regime = Column(Enum(VolatilityRegime), nullable=False, default=VolatilityRegime.NORMAL)
    base_drift = Column(Float, nullable=False, default=0.001)  # 0.1% base drift
    current_drift = Column(Float, nullable=False, default=0.0)
    volatility_multiplier = Column(Float, nullable=False, default=1.0)

    # Global economy influence
    global_economy_weight = Column(Float, nullable=False, default=0.5)
    sector_weight = Column(Float, nullable=False, default=0.3)
    idiosyncratic_weight = Column(Float, nullable=False, default=0.2)

    # Events and special states
    event_active = Column(Boolean, nullable=False, default=False)
    event_magnitude = Column(Float, nullable=False, default=0.0)
    event_duration = Column(Integer, nullable=False, default=0)  # seconds

    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_tick_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Stock(symbol='{self.symbol}', price={self.current_price}, sector={self.sector.value})>"

