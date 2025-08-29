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
import httpx
from config import settings

from models.connection import SessionLocal
from models.market.stocks_model import Stock, Sector, VolatilityRegime, LiquidityTier
from models.market.global_fund_model import GlobalFund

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
        self.tick_interval = settings.worker_tick_interval
        self.is_running = False
        self.event_probability = 0.05  # 5% chance of event per tick
        self.webhook_every_n_ticks = settings.webhook_every_n_ticks
        self._tick_counter = 0
        self._active_trader_ids: set[str] = set()

        for sector in Sector:
            self.sector_indices[sector] = 0.0

    def calculate_global_economy_index(self, db: Session) -> float:
        base_economy = random.uniform(-0.002, 0.002)

        try:
            total_volume = db.query(func.sum(Stock.volume)).scalar() or 0
            volume_multiplier = min(total_volume / 1000000, 2.0)  # Cap at 2x
        except:
            volume_multiplier = 1.0

        flow_influence = self.market_signals.net_buy_flow * 0.001

        fund = db.query(GlobalFund).first()
        liquidity_influence = 0.0
        if fund:
            liquidity_ratio = max(0.0, min(1.0, fund.cash_balance / (fund.cash_balance + fund.total_loans_outstanding + 1)))
            liquidity_influence = (liquidity_ratio - 0.5) * 0.01

        
        economy_index = (
            base_economy * 0.35 +
            volume_multiplier * 0.25 +
            flow_influence * 0.25 +
            liquidity_influence * 0.15
        )

    
        self.global_economy_index = (
            self.global_economy_index * 0.8 +
            economy_index * 0.2
        )


        self.global_economy_index = max(-0.01, min(0.01, self.global_economy_index))

        return self.global_economy_index

    def calculate_sector_indices(self) -> Dict[Sector, float]:

        for sector in Sector:

            global_influence = self.global_economy_index * 0.6
            sector_noise = random.uniform(-0.001, 0.001)  # -0.1% to +0.1%


            if sector in [Sector.TECH, Sector.MEME]:
                sector_noise *= 2.0

            new_index = global_influence + sector_noise

            self.sector_indices[sector] = (
                self.sector_indices[sector] * 0.7 +
                new_index * 0.3
            )

        return self.sector_indices

    def record_user_trade(self, discord_id: str, action: str, stock: Stock, quantity: int, execution_price: float) -> None:
        self.market_signals.trade_count += 1
        self.market_signals.total_volume += max(0, quantity)
        if action.lower() == "buy":
            self.market_signals.net_buy_flow += quantity
        else:
            self.market_signals.net_buy_flow -= quantity

        self._active_trader_ids.add(discord_id)
        self.market_signals.unique_traders = len(self._active_trader_ids)

        stock.volume += quantity
        impact = min(0.005, 0.0001 * quantity)
        if action.lower() == "buy":
            stock.current_price = max(0.01, stock.current_price * (1 + impact))
        else:
            stock.current_price = max(0.01, stock.current_price * (1 - impact))

    def update_volatility_regimes(self, stocks: List[Stock]) -> None:

        for stock in stocks:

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

        drift = (
            global_index * stock.global_economy_weight +
            sector_index * stock.sector_weight +
            random.uniform(-0.001, 0.001) * stock.idiosyncratic_weight
        )


        if stock.event_active:
            drift += stock.event_magnitude * 0.002
            stock.event_duration -= 10
            if stock.event_duration <= 0:
                stock.event_active = False
                stock.event_magnitude = 0.0


        random_walk = random.gauss(0, 0.005) * stock.volatility_multiplier


        price_change_pct = drift + random_walk


        target_price = stock.previous_close
        reversion_strength = 0.1
        price_change_pct -= reversion_strength * (stock.current_price - target_price) / target_price


        new_price = stock.current_price * (1 + price_change_pct)


        new_price = max(0.01, new_price)


        max_change = stock.current_price * 0.10
        new_price = max(stock.current_price - max_change, min(stock.current_price + max_change, new_price))

        return new_price

    def trigger_random_events(self, stocks: List[Stock]) -> None:
        if random.random() < self.event_probability:
            affected_stocks = random.sample(stocks, min(len(stocks), random.randint(3, 8)))

 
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

    async def run_tick(self):

        with SessionLocal() as db:
            stocks = db.query(Stock).all()
            if not stocks:
                logger.warning("No stocks found in database")
                return 0, 0.0

            global_index = self.calculate_global_economy_index(db)
            sector_indices = self.calculate_sector_indices()

            self.update_volatility_regimes(stocks)
            self.trigger_random_events(stocks)

            for stock in stocks:
                sector_index = sector_indices[stock.sector]
                new_price = self.simulate_price_tick(stock, global_index, sector_index)
                stock.previous_close = stock.current_price
                stock.current_price = new_price
                if new_price > stock.daily_high:
                    stock.daily_high = new_price
                if new_price < stock.daily_low or stock.daily_low == 0:
                    stock.daily_low = new_price
                stock.last_tick_at = datetime.utcnow()

            db.commit()
            return len(stocks), global_index

    async def price_update_cycle(self):

        while self.is_running:
            try:
                updated_count, global_index = await self.run_tick()
                self._tick_counter += 1
                if self._tick_counter % self.webhook_every_n_ticks == 0:
                    try:
                        await self._notify_discord(updated_count, global_index)
                    except Exception as notify_err:
                        logger.error(f"Discord notify error: {notify_err}")

            except Exception as e:
                logger.error(f"Error in price update cycle: {e}")

            await asyncio.sleep(self.tick_interval)

    def start_worker(self, background_tasks: BackgroundTasks):

        if not self.is_running:
            self.is_running = True
            background_tasks.add_task(self.price_update_cycle)
            logger.info("Stock price worker started")

    def stop_worker(self):
 
        self.is_running = False
        logger.info("Stock price worker stopped")

price_worker = PriceWorker()

    
    
    
async def send_discord_message(webhook_url: str, content: str) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        await client.post(webhook_url, json={"content": content})

def _format_float(value: float) -> str:
    return f"{value:.4f}"

def _utc_iso() -> str:
    return datetime.utcnow().isoformat()

async def _noop(*args, **kwargs):
    return None

def _get_webhook_sender():
    url = settings.discord_webhook_url
    if url:
        return lambda content: send_discord_message(url, content)
    return _noop

async def _notify_discord_stub(updated_count: int, global_index: float) -> None:
    sender = _get_webhook_sender()
    content = (
        f"StockyBot tick | updated: {updated_count} | global_idx: {_format_float(global_index)} | "
        f"time: {_utc_iso()}"
    )
    await sender(content)


PriceWorker._notify_discord = staticmethod(_notify_discord_stub)
