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

        
    current_price = Column(Float, nullable=False)
    previous_close = Column(Float, nullable=False, default=0.0)
    daily_high = Column(Float, nullable=False, default=0.0)
    daily_low = Column(Float, nullable=False, default=0.0)
    open_price = Column(Float, nullable=False, default=0.0)
    

    week_52_high = Column(Float, nullable=True)
    week_52_low = Column(Float, nullable=True)
    price_20d_ma = Column(Float, nullable=True)
    price_50d_ma = Column(Float, nullable=True)
    

    bid_price = Column(Float, nullable=True)
    ask_price = Column(Float, nullable=True)
    spread_percentage = Column(Float, nullable=True)
    order_book_depth = Column(Float, nullable=False, default=1.0)
    after_hours_price = Column(Float, nullable=True)


    market_cap = Column(Float, nullable=False, default=0.0)
    volume = Column(Integer, nullable=False, default=0)
    avg_volume_30d = Column(Float, nullable=True, default=0.0)
    liquidity_tier = Column(Enum(LiquidityTier), nullable=False, default=LiquidityTier.MID)
    liquidity_score = Column(Float, nullable=False, default=1.0)
    

    pe_ratio = Column(Float, nullable=True)
    eps = Column(Float, nullable=True)
    dividend_yield = Column(Float, nullable=True, default=0.0)
    beta = Column(Float, nullable=True, default=1.0)
    

    sub_sector = Column(String, nullable=True)
    industry_classification = Column(String, nullable=True)

    # Simulation data
    volatility_regime = Column(Enum(VolatilityRegime), nullable=False, default=VolatilityRegime.NORMAL)
    base_drift = Column(Float, nullable=False, default=0.001)  # 0.1% base drift
    current_drift = Column(Float, nullable=False, default=0.0)
    volatility_multiplier = Column(Float, nullable=False, default=1.0)
    

    realized_volatility_30d = Column(Float, nullable=True)
    implied_volatility = Column(Float, nullable=True)
    volatility_skew = Column(Float, nullable=False, default=0.0)


    global_economy_weight = Column(Float, nullable=False, default=0.5)
    sector_weight = Column(Float, nullable=False, default=0.3)
    idiosyncratic_weight = Column(Float, nullable=False, default=0.2)
    correlation_with_market = Column(Float, nullable=False, default=0.7)
        

    prediction_confidence = Column(Float, nullable=False, default=0.5)
    risk_score = Column(Float, nullable=False, default=1.0)
    last_prediction_accuracy = Column(Float, nullable=True)


    event_active = Column(Boolean, nullable=False, default=False)
    event_magnitude = Column(Float, nullable=False, default=0.0)
    event_duration = Column(Integer, nullable=False, default=0)  # seconds
    
    circuit_breaker_level = Column(Integer, nullable=False, default=0)
    max_daily_change_pct = Column(Float, nullable=False, default=0.20)
    trading_halted = Column(Boolean, nullable=False, default=False)
    trading_suspended_until = Column(DateTime(timezone=True), nullable=True)
    
    news_sentiment_score = Column(Float, nullable=False, default=0.0)
    social_sentiment_score = Column(Float, nullable=False, default=0.0)    

    data_quality_score = Column(Float, nullable=False, default=1.0)
    last_data_validation = Column(DateTime(timezone=True), nullable=True)
    data_source_reliability = Column(Float, nullable=False, default=1.0)
    
    model_version = Column(String, nullable=False, default="1.0")
    last_model_update = Column(DateTime(timezone=True), nullable=True)
    prediction_horizon_days = Column(Integer, nullable=False, default=1)
    backtest_sharpe_ratio = Column(Float, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_tick_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Stock(symbol='{self.symbol}', price={self.current_price}, sector={self.sector.value})>"

