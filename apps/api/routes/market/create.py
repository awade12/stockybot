from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from models.connection import SessionLocal
from models.market.stocks_model import Stock, Sector, LiquidityTier
from worker.price_worker import price_worker
from openai import OpenAI
from config import settings
import json
from difflib import SequenceMatcher
import re

router = APIRouter(prefix="/market", tags=["market"])

REAL_TICKER_BANLIST = {
    "AAPL","AMZN","MSFT","GOOGL","GOOG","META","NFLX","NVDA","TSLA","XOM","CVX","JPM","BAC","JNJ","PFE","WMT","GME","AMC","CLOV","ORCL","IBM","INTC","AMD","UBER","LYFT","SHOP","SQ","PYPL","KO","PEP","T","VZ","DIS","NKE","MA","V","C","GS"
}

REAL_NAME_BANLIST = {
    "Apple Inc","Alphabet Inc","Google","Microsoft Corp","Microsoft","Tesla Inc","Amazon.com Inc","Meta Platforms","Netflix Inc","NVIDIA Corporation","Exxon Mobil","Chevron Corp","JPMorgan Chase","Bank of America","Johnson & Johnson","Pfizer Inc","Walmart Inc","GameStop Corp","AMC Entertainment","Clover Health","Oracle Corporation","IBM","Intel Corporation","Advanced Micro Devices","Uber Technologies","Lyft","Shopify","Block Inc","PayPal","The Coca-Cola Company","PepsiCo","AT&T","Verizon","The Walt Disney Company","Nike","Mastercard","Visa","Citigroup","Goldman Sachs"
}

def is_name_too_real(name: str) -> bool:
    n = name.strip().lower()
    for real in REAL_NAME_BANLIST:
        r = real.strip().lower()
        if n == r:
            return True
        if SequenceMatcher(None, n, r).ratio() > 0.985:
            return True
    return False

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def parse_strict_json(text: str):
    if text is None:
        raise ValueError("Empty response")
    t = str(text).strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", t)
    for b in blocks:
        s = b.strip()
        try:
            return json.loads(s)
        except Exception:
            continue
    start = t.find("{")
    if start != -1:
        in_str = False
        esc = False
        depth = 0
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        candidate = t[start:i+1]
                        try:
                            return json.loads(candidate)
                        except Exception:
                            break
    raise ValueError("No valid JSON found")

@router.get("/status")
async def get_market_status():
    return JSONResponse(content={
        "worker_running": price_worker.is_running,
        "tick_interval": price_worker.tick_interval,
        "global_economy_index": price_worker.global_economy_index,
        "sector_indices": {sector.value: index for sector, index in price_worker.sector_indices.items()},
        "active_events_probability": price_worker.event_probability
    })

@router.get("/stocks")
async def get_all_stocks(db: Session = Depends(get_db)):
    try:
        stocks = db.query(Stock).all()
        return JSONResponse(content=[
            {
                "symbol": stock.symbol,
                "name": stock.name,
                "sector": stock.sector.value,
                "current_price": round(stock.current_price, 2),
                "previous_close": round(stock.previous_close, 2),
                "daily_high": round(stock.daily_high, 2),
                "daily_low": round(stock.daily_low, 2),
                "volume": stock.volume,
                "volatility_regime": stock.volatility_regime.value,
                "event_active": stock.event_active,
                "liquidity_tier": stock.liquidity_tier.value,
                "last_tick_at": stock.last_tick_at.isoformat() if stock.last_tick_at else None
            } for stock in stocks
        ])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching stocks: {str(e)}")

@router.post("/initialize")
async def initialize_sample_stocks(db: Session = Depends(get_db)):
    try:
        existing_count = db.query(Stock).count()
        if existing_count > 0:
            raise HTTPException(status_code=400, detail="Stocks already exist in database")

        if not settings.openai_api_key:
            raise HTTPException(status_code=500, detail="Missing OpenAI API key")

        client = OpenAI(api_key=settings.openai_api_key)

        target_count = 500
        allowed_sectors = [s.value for s in Sector]

        def request_payload(batch_count: int) -> str:
            return (
                f"Generate {batch_count} unique, fictional US stock tickers across these sectors: {allowed_sectors}. "
                f"Fictional means not real companies or tickers; make names oddly similar but clearly different (vowel swaps, consonant shifts). "
                f"Avoid any exact real names/tickers such as {sorted(list(REAL_TICKER_BANLIST))[:15]}. "
                f"Return strict JSON only with this exact schema: "
                f"{{\"stocks\": [{{\"symbol\": \"AAPQ\", \"name\": \"Pear Systems\", \"sector\": \"tech\", \"price\": 150.0, \"liquidity_tier\": \"blue_chip\"}}]}}. "
                f"Rules: symbols 1-5 uppercase letters; sectors in {allowed_sectors}; liquidity_tier in [\"blue_chip\", \"mid\", \"meme\"]; prices realistic positive floats; no duplicates; fictionalized only."
            )

        def generate_batch(batch_count: int):
            prompt = request_payload(batch_count)
            completion = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You generate financial data. Respond with strict JSON only."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            content = completion.choices[0].message.content
            return parse_strict_json(content)

        seen_symbols = set()
        tier_map = {
            "blue_chip": LiquidityTier.BLUE_CHIP,
            "mid": LiquidityTier.MID,
            "meme": LiquidityTier.MEME,
        }
        valid_items = []
        breakdown = {
            "invalid_schema": 0,
            "missing_fields": 0,
            "price_invalid": 0,
            "symbol_format": 0,
            "sector_invalid": 0,
            "duplicate_in_payload": 0,
            "duplicate_across_batches": 0,
            "real_ticker_banned": 0,
            "name_too_real": 0,
        }
        total_received = 0
        attempts = 0
        max_attempts = 12

        while len(valid_items) < target_count and attempts < max_attempts:
            attempts += 1
            remaining = target_count - len(valid_items)
            batch_size = 100 if remaining >= 100 else remaining
            try:
                data = generate_batch(batch_size)
            except Exception:
                breakdown["invalid_schema"] += batch_size
                continue
            items = data.get("stocks", []) if isinstance(data, dict) else []
            if not isinstance(items, list):
                breakdown["invalid_schema"] += batch_size
                continue
            total_received += len(items)
            batch_seen = set()
            for item in items:
                if not isinstance(item, dict):
                    breakdown["invalid_schema"] += 1
                    continue
                symbol = str(item.get("symbol", "")).upper().strip()
                name = str(item.get("name", "")).strip()
                sector_raw = str(item.get("sector", "")).lower().strip()
                tier_raw = str(item.get("liquidity_tier", "mid")).lower().strip()
                price_val = item.get("price")
                if symbol == "" or name == "" or price_val is None:
                    breakdown["missing_fields"] += 1
                    continue
                try:
                    price = float(price_val)
                except Exception:
                    breakdown["price_invalid"] += 1
                    continue
                if price <= 0:
                    breakdown["price_invalid"] += 1
                    continue
                if len(symbol) > 5 or (not symbol.isalnum()):
                    breakdown["symbol_format"] += 1
                    continue
                if sector_raw not in [s.value for s in Sector]:
                    breakdown["sector_invalid"] += 1
                    continue
                if symbol in batch_seen:
                    breakdown["duplicate_in_payload"] += 1
                    continue
                if symbol in seen_symbols:
                    breakdown["duplicate_across_batches"] += 1
                    continue
                if symbol in REAL_TICKER_BANLIST:
                    breakdown["real_ticker_banned"] += 1
                    continue
                if is_name_too_real(name):
                    breakdown["name_too_real"] += 1
                    continue

                batch_seen.add(symbol)
                seen_symbols.add(symbol)
                try:
                    sector_enum = Sector(sector_raw)
                except Exception:
                    breakdown["sector_invalid"] += 1
                    continue
                tier_enum = tier_map.get(tier_raw, LiquidityTier.MID)
                valid_items.append({
                    "symbol": symbol,
                    "name": name,
                    "sector": sector_enum,
                    "price": price,
                    "tier": tier_enum,
                })
                if len(valid_items) >= target_count:
                    break

        if not valid_items:
            raise HTTPException(status_code=400, detail="No valid stocks generated")

        existing_rows = (
            db.query(Stock.symbol)
            .filter(Stock.symbol.in_([s["symbol"] for s in valid_items]))
            .all()
        )
        existing_symbols = {row[0] for row in existing_rows}
        candidates = [s for s in valid_items if s["symbol"] not in existing_symbols]
        skipped_db_dupe = len(valid_items) - len(candidates)

        created = 0
        for s in candidates:
            stock = Stock(
                symbol=s["symbol"],
                name=s["name"],
                sector=s["sector"],
                current_price=s["price"],
                previous_close=s["price"],
                daily_high=s["price"],
                daily_low=s["price"],
                open_price=s["price"],
                market_cap=s["price"] * 1000000000,
                liquidity_tier=s["tier"],
                liquidity_score=1.0 if s["tier"] == LiquidityTier.BLUE_CHIP else 0.7 if s["tier"] == LiquidityTier.MID else 0.3,
            )
            db.add(stock)
            created += 1

        if created > 0:
            db.commit()

        return JSONResponse(content={
            "message": f"Created {created} stocks",
            "target": target_count,
            "attempts": attempts,
            "received_total": total_received,
            "valid_after_rules": len(valid_items),
            "skipped_by_db_dupe": skipped_db_dupe,
            "skipped_breakdown": breakdown,
            "remaining_to_target": max(0, target_count - created),
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error initializing stocks: {str(e)}")

@router.post("/generate")
async def generate_stocks(sector: str, count: int = 10, db: Session = Depends(get_db)):
    try:
        sector_enum = Sector(sector.lower())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid sector")

    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="Missing OpenAI API key")

    try:
        client = OpenAI(api_key=settings.openai_api_key)

        requested_count = max(1, min(50, count))
        prompt = (
            f"Generate {requested_count} unique, fictional US stock tickers for the sector '{sector_enum.value}'. "
            f"Fictional means not real companies or tickers; make names oddly similar but clearly different. "
            f"Avoid any exact real names/tickers (e.g., {sorted(list(REAL_TICKER_BANLIST))[:12]}). "
            f"Return strict JSON matching this schema: "
            f"{{\"stocks\": [{{\"symbol\": \"AAPQ\", \"name\": \"Pear Systems\", \"price\": 150.0, \"liquidity_tier\": \"blue_chip\"}}]}}. "
            f"Use only liquidity_tier values: [\"blue_chip\", \"mid\", \"meme\"]; symbols 1-5 uppercase letters; prices positive realistic floats; no duplicates; fictionalized only."
        )

        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a financial data generator. Respond with strict JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
        )

        content = completion.choices[0].message.content
        try:
            data = parse_strict_json(content)
            items = data.get("stocks", []) if isinstance(data, dict) else []
        except Exception:
            raise HTTPException(status_code=500, detail="Failed to parse OpenAI response")

        seen_symbols = set()
        generated = []
        for item in items:
            symbol = str(item.get("symbol", "")).upper().strip()
            name = str(item.get("name", "")).strip()
            try:
                price = float(item.get("price"))
            except Exception:
                continue
            tier_raw = str(item.get("liquidity_tier", "mid")).lower().strip()

            if not symbol or not name or price <= 0:
                continue
            if len(symbol) > 5 or not symbol.isalnum():
                continue
            if symbol in seen_symbols:
                continue
            if symbol in REAL_TICKER_BANLIST:
                continue
            if is_name_too_real(name):
                continue
            seen_symbols.add(symbol)
            generated.append({"symbol": symbol, "name": name, "price": price, "tier": tier_raw})
            if len(generated) >= requested_count:
                break

        if not generated:
            raise HTTPException(status_code=400, detail="No valid stocks generated")

        existing_rows = (
            db.query(Stock.symbol)
            .filter(Stock.symbol.in_([s["symbol"] for s in generated]))
            .all()
        )
        existing_symbols = {row[0] for row in existing_rows}
        candidates = [s for s in generated if s["symbol"] not in existing_symbols]

        tier_map = {
            "blue_chip": LiquidityTier.BLUE_CHIP,
            "mid": LiquidityTier.MID,
            "meme": LiquidityTier.MEME,
        }

        created = 0
        for s in candidates:
            tier = tier_map.get(s["tier"], LiquidityTier.MID)
            stock = Stock(
                symbol=s["symbol"],
                name=s["name"],
                sector=sector_enum,
                current_price=s["price"],
                previous_close=s["price"],
                daily_high=s["price"],
                daily_low=s["price"],
                open_price=s["price"],
                market_cap=s["price"] * 1000000000,
                liquidity_tier=tier,
                liquidity_score=1.0 if tier == LiquidityTier.BLUE_CHIP else 0.7 if tier == LiquidityTier.MID else 0.3,
            )
            db.add(stock)
            created += 1

        if created > 0:
            db.commit()

        return JSONResponse(content={"created": created, "skipped": len(generated) - created})

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating stocks: {str(e)}")
