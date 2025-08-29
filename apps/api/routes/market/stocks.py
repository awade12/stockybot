from fastapi import APIRouter, Query, HTTPException, Response
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func
import io
import csv

from models.connection import SessionLocal
from models.market.stocks_model import Stock, Sector, LiquidityTier


router = APIRouter(prefix="/stocks", tags=["stocks"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/")
def list_stocks(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    sector: Optional[str] = Query(None),
    liquidity: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
):
    with SessionLocal() as db:
        query = db.query(Stock)

        if sector:
            try:
                query = query.filter(Stock.sector == Sector(sector.lower()))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid sector. Valid: {[s.value for s in Sector]}")

        if liquidity:
            try:
                query = query.filter(Stock.liquidity_tier == LiquidityTier(liquidity.lower()))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid liquidity tier. Valid: {[l.value for l in LiquidityTier]}")

        if search:
            like = f"%{search}%"
            query = query.filter((Stock.symbol.ilike(like)) | (Stock.name.ilike(like)))

        items = query.offset(offset).limit(limit).all()
        return {
            "count": len(items),
            "items": [
                {
                    "id": s.id,
                    "symbol": s.symbol,
                    "name": s.name,
                    "sector": s.sector.value,
                    "price": s.current_price,
                    "market_cap": s.market_cap,
                    "pe_ratio": s.pe_ratio,
                    "liquidity_tier": s.liquidity_tier.value,
                }
                for s in items
            ],
        }


@router.get("/symbol/{symbol}")
def get_by_symbol(symbol: str):
    with SessionLocal() as db:
        s = db.query(Stock).filter(Stock.symbol == symbol.upper()).first()
        if not s:
            raise HTTPException(status_code=404, detail="Stock not found")
        return _serialize_stock(s)


@router.get("/{stock_id}")
def get_by_id(stock_id: int):
    with SessionLocal() as db:
        s = db.query(Stock).filter(Stock.id == stock_id).first()
        if not s:
            raise HTTPException(status_code=404, detail="Stock not found")
        return _serialize_stock(s)


@router.get("/stats/basic")
def stats_basic():
    with SessionLocal() as db:
        total = db.query(func.count(Stock.id)).scalar() or 0
        by_sector = {
            sector.value: db.query(func.count(Stock.id)).filter(Stock.sector == sector).scalar() or 0
            for sector in Sector
        }
        min_price = db.query(func.min(Stock.current_price)).scalar()
        max_price = db.query(func.max(Stock.current_price)).scalar()
        avg_price = db.query(func.avg(Stock.current_price)).scalar()

        return {
            "total": total,
            "by_sector": by_sector,
            "price_range": {
                "min": min_price,
                "max": max_price,
                "avg": avg_price,
            },
        }


@router.get("/stats/liquidity")
def stats_liquidity():
    with SessionLocal() as db:
        by_tier = {
            tier.value: db.query(func.count(Stock.id)).filter(Stock.liquidity_tier == tier).scalar() or 0
            for tier in LiquidityTier
        }
        avg_liquidity_score = db.query(func.avg(Stock.liquidity_score)).scalar()
        return {"by_tier": by_tier, "avg_liquidity_score": avg_liquidity_score}


def _serialize_stock(s: Stock) -> dict:
    return {
        "id": s.id,
        "symbol": s.symbol,
        "name": s.name,
        "sector": s.sector.value,
        "sub_sector": s.sub_sector,
        "industry": s.industry_classification,
        "prices": {
            "current": s.current_price,
            "previous_close": s.previous_close,
            "open": s.open_price,
            "high": s.daily_high,
            "low": s.daily_low,
            "week_52_high": s.week_52_high,
            "week_52_low": s.week_52_low,
        },
        "market": {
            "market_cap": s.market_cap,
            "volume": s.volume,
            "avg_volume_30d": s.avg_volume_30d,
            "liquidity_tier": s.liquidity_tier.value,
            "liquidity_score": s.liquidity_score,
        },
        "fundamentals": {
            "pe_ratio": s.pe_ratio,
            "eps": s.eps,
            "dividend_yield": s.dividend_yield,
            "beta": s.beta,
        },
        "risk": {
            "volatility_regime": s.volatility_regime.value,
            "volatility_multiplier": s.volatility_multiplier,
            "realized_volatility_30d": s.realized_volatility_30d,
            "implied_volatility": s.implied_volatility,
            "volatility_skew": s.volatility_skew,
            "prediction_confidence": s.prediction_confidence,
            "risk_score": s.risk_score,
            "correlation_with_market": s.correlation_with_market,
        },
        "events": {
            "active": s.event_active,
            "magnitude": s.event_magnitude,
            "duration": s.event_duration,
            "circuit_breaker_level": s.circuit_breaker_level,
            "trading_halted": s.trading_halted,
        },
        "sentiment": {
            "news": s.news_sentiment_score,
            "social": s.social_sentiment_score,
        },
        "meta": {
            "created_at": s.created_at,
            "updated_at": s.updated_at,
            "last_tick_at": s.last_tick_at,
            "model_version": s.model_version,
        },
    }


@router.get("/movers")
def movers(
    by: str = Query("price_change_pct"),
    direction: str = Query("desc"),
    limit: int = Query(50, ge=1, le=500),
):
    valid_by = {"price_change_pct", "market_cap", "volume", "pe_ratio", "liquidity_score"}
    if by not in valid_by:
        raise HTTPException(status_code=400, detail=f"Invalid 'by'. Valid: {sorted(list(valid_by))}")

    desc = direction.lower() != "asc"

    with SessionLocal() as db:
        query = db.query(Stock)
        # Compute price change pct on the fly
        if by == "price_change_pct":
            change_expr = (Stock.current_price - Stock.previous_close) / func.nullif(Stock.previous_close, 0)
            query = query.order_by(change_expr.desc() if desc else change_expr.asc())
        else:
            col = getattr(Stock, by)
            query = query.order_by(col.desc() if desc else col.asc())

        items = query.limit(limit).all()
        def row(s: Stock):
            price_change_pct = None
            if s.previous_close:
                price_change_pct = (s.current_price - s.previous_close) / s.previous_close
            return {
                "symbol": s.symbol,
                "name": s.name,
                "sector": s.sector.value,
                "price": s.current_price,
                "previous_close": s.previous_close,
                "price_change_pct": price_change_pct,
                "market_cap": s.market_cap,
                "volume": s.volume,
                "pe_ratio": s.pe_ratio,
                "liquidity_score": s.liquidity_score,
            }
        return {"count": len(items), "items": [row(s) for s in items]}


@router.get("/sectors/heatmap")
def sectors_heatmap():
    with SessionLocal() as db:
        heat = []
        for sector in Sector:
            sector_items = db.query(Stock).filter(Stock.sector == sector).all()
            count = len(sector_items)
            if count == 0:
                heat.append({"sector": sector.value, "count": 0})
                continue
            avg_change = sum(
                [
                    ((s.current_price - s.previous_close) / s.previous_close) if s.previous_close else 0.0
                    for s in sector_items
                ]
            ) / count
            avg_sentiment = sum([s.news_sentiment_score for s in sector_items]) / count
            total_vol = sum([s.volume for s in sector_items])
            heat.append({
                "sector": sector.value,
                "count": count,
                "avg_price_change_pct": avg_change,
                "avg_news_sentiment": avg_sentiment,
                "total_volume": total_vol,
            })
        return {"sectors": heat}


@router.get("/autocomplete")
def autocomplete(q: str = Query(..., min_length=1), limit: int = Query(10, ge=1, le=50)):
    with SessionLocal() as db:
        like = f"{q}%"
        items = (
            db.query(Stock)
            .filter((Stock.symbol.ilike(like)) | (Stock.name.ilike(f"%{q}%")))
            .order_by(Stock.symbol.asc())
            .limit(limit)
            .all()
        )
        return [
            {"symbol": s.symbol, "name": s.name, "sector": s.sector.value, "price": s.current_price}
            for s in items
        ]


@router.get("/screener")
def screener(
    sector: Optional[str] = None,
    liquidity: Optional[str] = None,
    volatility: Optional[str] = None,
    price_min: Optional[float] = None,
    price_max: Optional[float] = None,
    mc_min: Optional[float] = Query(None, alias="market_cap_min"),
    mc_max: Optional[float] = Query(None, alias="market_cap_max"),
    beta_min: Optional[float] = None,
    beta_max: Optional[float] = None,
    dividend_min: Optional[float] = None,
    sentiment_min: Optional[float] = None,
    event_active: Optional[bool] = None,
    trading_halted: Optional[bool] = None,
    sort: Optional[str] = Query(None, description="e.g. -market_cap, price, pe_ratio"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    with SessionLocal() as db:
        q = db.query(Stock)
        try:
            if sector:
                q = q.filter(Stock.sector == Sector(sector.lower()))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid sector. Valid: {[s.value for s in Sector]}")
        try:
            if liquidity:
                q = q.filter(Stock.liquidity_tier == LiquidityTier(liquidity.lower()))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid liquidity tier. Valid: {[l.value for l in LiquidityTier]}")
        if volatility:
            from models.market.stocks_model import VolatilityRegime
            try:
                q = q.filter(Stock.volatility_regime == VolatilityRegime(volatility.lower()))
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid volatility regime")
        if price_min is not None:
            q = q.filter(Stock.current_price >= price_min)
        if price_max is not None:
            q = q.filter(Stock.current_price <= price_max)
        if mc_min is not None:
            q = q.filter(Stock.market_cap >= mc_min)
        if mc_max is not None:
            q = q.filter(Stock.market_cap <= mc_max)
        if beta_min is not None:
            q = q.filter(Stock.beta >= beta_min)
        if beta_max is not None:
            q = q.filter(Stock.beta <= beta_max)
        if dividend_min is not None:
            q = q.filter(Stock.dividend_yield >= dividend_min)
        if sentiment_min is not None:
            q = q.filter(Stock.news_sentiment_score >= sentiment_min)
        if event_active is not None:
            q = q.filter(Stock.event_active == event_active)
        if trading_halted is not None:
            q = q.filter(Stock.trading_halted == trading_halted)

        if sort:
            # support comma-separated keys
            sort_keys = [s.strip() for s in sort.split(",")]
            for key in sort_keys:
                desc = key.startswith("-")
                field = key[1:] if desc else key
                if not hasattr(Stock, field):
                    continue
                col = getattr(Stock, field)
                q = q.order_by(col.desc() if desc else col.asc())

        items = q.offset(offset).limit(limit).all()
        return {"count": len(items), "items": [_serialize_stock(s) for s in items]}


@router.get("/export.csv")
def export_csv(
    sector: Optional[str] = None,
    limit: int = Query(1000, ge=1, le=10000),
):
    with SessionLocal() as db:
        q = db.query(Stock)
        if sector:
            try:
                q = q.filter(Stock.sector == Sector(sector.lower()))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid sector. Valid: {[s.value for s in Sector]}")
        rows = q.limit(limit).all()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "symbol", "name", "sector", "price", "market_cap", "volume"])
        for s in rows:
            writer.writerow([s.id, s.symbol, s.name, s.sector.value, s.current_price, s.market_cap, s.volume])
        return Response(content=buf.getvalue(), media_type="text/csv")


@router.get("/random")
def random_pick(limit: int = Query(10, ge=1, le=100)):
    with SessionLocal() as db:
        items = db.query(Stock).order_by(func.random()).limit(limit).all()
        return [
            {"symbol": s.symbol, "name": s.name, "sector": s.sector.value, "price": s.current_price}
            for s in items
        ]


# # Admin (no auth yet) — ensure network protections in prod
# @router.post("/admin/worker/start")
# def admin_worker_start():
#     price_worker.is_running = True
#     return {"status": "started"}


# @router.post("/admin/worker/stop")
# def admin_worker_stop():
#     price_worker.is_running = False
#     return {"status": "stopped"}


# @router.post("/admin/worker/tick")
# async def admin_worker_tick():
#     count, gi = await price_worker.run_tick()
#     return {"updated": count, "global_index": gi}



 
