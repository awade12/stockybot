import asyncio
import logging
import random
import math
from datetime import datetime, timedelta
from typing import Dict, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import BackgroundTasks
import psutil

from models.connection import SessionLocal
from models.market.stocks_model import Stock, Sector, VolatilityRegime, LiquidityTier

logger = logging.getLogger(__name__)

class MarketSignals:
    def __init__(self):
        self.trade_count = 0
        self.total_volume = 0
        self.unique_traders = 0
        self.net_buy_flow = 0.0
        self.command_rate = 0.0
        self.cash_invested_ratio = 0.5  # Default 50%

    def reset(self):
        self.trade_count = 0
        self.total_volume = 0
        self.unique_traders = 0
        self.net_buy_flow = 0.0
        self.command_rate = 0.0

class PriceWorker:

    def __init__(self):
        self.market_signals = MarketSignals()
        self.global_economy_index = 0.0
        self.sector_indices: Dict[Sector, float] = {}
        self.tick_interval = 10  # seconds
        self.is_running = False
        self.event_probability = 0.05  # 5% chance of event per tick

        for sector in Sector:
            self.sector_indices[sector] = 0.0

    def calculate_global_economy_index(self, db: Session) -> float:
        base_economy = random.uniform(-0.002, 0.002)  # -0.2% to +0.2%

        try:
            total_volume = db.query(func.sum(Stock.volume)).scalar() or 0
            volume_multiplier = min(total_volume / 1000000, 2.0)  # Cap at 2x
        except:
            volume_multiplier = 1.0

        flow_influence = self.market_signals.net_buy_flow * 0.001

        
        economy_index = (
            base_economy * 0.4 +
            volume_multiplier * 0.3 +
            flow_influence * 0.3
        )

        # Smooth the index (exponential moving average)
        self.global_economy_index = (
            self.global_economy_index * 0.8 +
            economy_index * 0.2
        )

        # Cap the index
        self.global_economy_index = max(-0.01, min(0.01, self.global_economy_index))

        return self.global_economy_index

    def calculate_sector_indices(self) -> Dict[Sector, float]:
        """Calculate sector-specific indices"""
        for sector in Sector:
            # Sector inherits part of global drift + sector noise
            global_influence = self.global_economy_index * 0.6
            sector_noise = random.uniform(-0.001, 0.001)  # -0.1% to +0.1%

            # Some sectors are more volatile
            if sector in [Sector.TECH, Sector.MEME]:
                sector_noise *= 2.0

            new_index = global_influence + sector_noise
            # Smooth sector indices
            self.sector_indices[sector] = (
                self.sector_indices[sector] * 0.7 +
                new_index * 0.3
            )

        return self.sector_indices

    def update_volatility_regimes(self, stocks: List[Stock]) -> None:
        """Update volatility regimes based on recent price variance"""
        for stock in stocks:
            # Calculate recent volatility (simplified)
            price_change_pct = abs(stock.current_price - stock.previous_close) / stock.previous_close

            if price_change_pct < 0.005:  # < 0.5% change
                stock.volatility_regime = VolatilityRegime.CALM
                stock.volatility_multiplier = 0.2
            elif price_change_pct > 0.02:  # > 2% change
                stock.volatility_regime = VolatilityRegime.TURBULENT
                stock.volatility_multiplier = random.uniform(2.0, 3.0)
            else:
                stock.volatility_regime = VolatilityRegime.NORMAL
                stock.volatility_multiplier = 1.0

    def simulate_price_tick(self, stock: Stock, global_index: float, sector_index: float) -> float:
        """Simulate a single price tick for a stock"""
        # Base drift from market influences
        drift = (
            global_index * stock.global_economy_weight +
            sector_index * stock.sector_weight +
            random.uniform(-0.001, 0.001) * stock.idiosyncratic_weight
        )

        # Add event influence if active
        if stock.event_active:
            drift += stock.event_magnitude * 0.002
            stock.event_duration -= 10
            if stock.event_duration <= 0:
                stock.event_active = False
                stock.event_magnitude = 0.0

        # Random walk component
        random_walk = random.gauss(0, 0.005) * stock.volatility_multiplier

        # Combine drift and random walk
        price_change_pct = drift + random_walk

        # Apply mean reversion (soft bands)
        target_price = stock.previous_close
        reversion_strength = 0.1
        price_change_pct -= reversion_strength * (stock.current_price - target_price) / target_price

        # Calculate new price
        new_price = stock.current_price * (1 + price_change_pct)

        # Apply price floor (minimum $0.01)
        new_price = max(0.01, new_price)

        # Apply circuit breaker (max 10% change per tick)
        max_change = stock.current_price * 0.10
        new_price = max(stock.current_price - max_change, min(stock.current_price + max_change, new_price))

        return new_price

    def trigger_random_events(self, stocks: List[Stock]) -> None:
        """Randomly trigger market events"""
        if random.random() < self.event_probability:
            # Select random stocks for the event
            affected_stocks = random.sample(stocks, min(len(stocks), random.randint(3, 8)))

            # Event types
            event_types = [
                ("earnings_surprise", random.uniform(-0.05, 0.05)),
                ("sector_news", random.uniform(-0.03, 0.03)),
                ("market_rumor", random.uniform(-0.02, 0.02)),
                ("economic_data", random.uniform(-0.04, 0.04))
            ]

            event_type, magnitude = random.choice(event_types)

            logger.info(".2f")

            for stock in affected_stocks:
                stock.event_active = True
                stock.event_magnitude = magnitude
                stock.event_duration = random.randint(60, 300)  # 1-5 minutes

    async def price_update_cycle(self):
        """Main price update cycle"""
        while self.is_running:
            try:
                with SessionLocal() as db:
                    # Get all stocks
                    stocks = db.query(Stock).all()
                    if not stocks:
                        logger.warning("No stocks found in database")
                        await asyncio.sleep(self.tick_interval)
                        continue

                    # Calculate market indices
                    global_index = self.calculate_global_economy_index(db)
                    sector_indices = self.calculate_sector_indices()

                    # Update volatility regimes
                    self.update_volatility_regimes(stocks)

                    # Trigger random events
                    self.trigger_random_events(stocks)

                    # Update each stock's price
                    for stock in stocks:
                        sector_index = sector_indices[stock.sector]
                        new_price = self.simulate_price_tick(stock, global_index, sector_index)

                        # Update price data
                        stock.previous_close = stock.current_price
                        stock.current_price = new_price

                        # Update daily high/low
                        if new_price > stock.daily_high:
                            stock.daily_high = new_price
                        if new_price < stock.daily_low or stock.daily_low == 0:
                            stock.daily_low = new_price

                        # Update timestamp
                        stock.last_tick_at = datetime.utcnow()

                    # Commit all changes
                    db.commit()

                    logger.debug(".4f")

            except Exception as e:
                logger.error(f"Error in price update cycle: {e}")

            await asyncio.sleep(self.tick_interval)

    def start_worker(self, background_tasks: BackgroundTasks):
        """Start the price worker"""
        if not self.is_running:
            self.is_running = True
            background_tasks.add_task(self.price_update_cycle)
            logger.info("Stock price worker started")

    def stop_worker(self):
        """Stop the price worker"""
        self.is_running = False
        logger.info("Stock price worker stopped")

price_worker = PriceWorker()
