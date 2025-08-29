from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

from models.connection import SessionLocal
from models.discord.user_model import User
from models.discord.holding_model import Holding
from models.market.stocks_model import Stock
from models.market.global_fund_model import GlobalFund
from worker.price_worker import price_worker


router = APIRouter(prefix="/trades", tags=["trades"])


class TradeRequest(BaseModel):
    discord_id: str = Field(...)
    action: str = Field(..., pattern="^(buy|sell)$")
    symbol: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)
    price_limit: Optional[float] = None
    mode: str = Field("simple", pattern="^(simple|advanced)$")
    fee_bps: Optional[int] = Field(5, ge=0, le=1000)


class TradeResponse(BaseModel):
    success: bool
    message: str
    balance: Optional[float] = None
    portfolio_value: Optional[float] = None
    executed_price: Optional[float] = None
    total_cost: Optional[float] = None
    symbol: Optional[str] = None
    quantity: Optional[int] = None
    mode: Optional[str] = None


class BorrowRequest(BaseModel):
    discord_id: str = Field(...)
    amount: float = Field(..., gt=0)


class RepayRequest(BaseModel):
    discord_id: str = Field(...)
    amount: float = Field(..., gt=0)


class HoldingOut(BaseModel):
    symbol: str
    quantity: float
    avg_cost: Optional[float]


class AdminFundDepositRequest(BaseModel):
    amount: float = Field(..., gt=0)


class AdminMarginRequest(BaseModel):
    discord_id: str = Field(...)
    enabled: bool = Field(...)
    limit: Optional[float] = Field(None, ge=0, le=100000)


def _accrue_interest(user: User) -> None:
    now = datetime.utcnow()
    if not user.last_interest_accrual:
        user.last_interest_accrual = now
        return
    elapsed_seconds = (now - user.last_interest_accrual).total_seconds()
    if elapsed_seconds <= 0 or user.loan_balance <= 0:
        user.last_interest_accrual = now
        return
    seconds_per_year = 365 * 24 * 3600
    rate_per_second = user.interest_rate_apy / seconds_per_year
    interest = user.loan_balance * rate_per_second * elapsed_seconds
    user.loan_balance += interest
    user.last_interest_accrual = now


@router.post("/", response_model=TradeResponse)
def trade(req: TradeRequest):
    action = req.action.lower()
    with SessionLocal() as db:
        stock = db.query(Stock).filter(Stock.symbol == req.symbol.upper()).first()
        if not stock:
            raise HTTPException(status_code=404, detail="Stock not found")

        user = db.query(User).filter(User.discord_id == req.discord_id).first()
        if not user:
            user = User(discord_id=req.discord_id, username=req.discord_id)
            db.add(user)
            db.flush()

        _accrue_interest(user)

        executed_price = stock.current_price
        if req.price_limit is not None:
            if action == "buy" and executed_price > req.price_limit:
                raise HTTPException(status_code=400, detail="Price above limit")
            if action == "sell" and executed_price < req.price_limit:
                raise HTTPException(status_code=400, detail="Price below limit")

        notional = executed_price * req.quantity

        if req.mode == "advanced":
            holding = db.query(Holding).filter(Holding.user_id == user.id, Holding.symbol == stock.symbol).first()
            if action == "buy":
                if user.balance < notional:
                    raise HTTPException(status_code=400, detail="Insufficient balance")
                user.balance -= notional
                if not holding:
                    holding = Holding(user_id=user.id, symbol=stock.symbol, quantity=0.0, avg_cost=None)
                    db.add(holding)
                    db.flush()
                prev_qty = holding.quantity or 0.0
                prev_cost = holding.avg_cost or 0.0
                new_qty = prev_qty + req.quantity
                new_avg_cost = ((prev_qty * prev_cost) + (req.quantity * executed_price)) / new_qty
                holding.quantity = new_qty
                holding.avg_cost = new_avg_cost
            else:
                if not holding or holding.quantity < req.quantity:
                    raise HTTPException(status_code=400, detail="Insufficient symbol holdings")
                holding.quantity -= req.quantity
                user.balance += notional
                if holding.quantity == 0:
                    holding.avg_cost = None

            # recompute portfolio value from holdings using current prices
            total_portfolio = 0.0
            user_holdings = db.query(Holding).filter(Holding.user_id == user.id).all()
            if user_holdings:
                symbols = [h.symbol for h in user_holdings if h.quantity and h.quantity > 0]
                if symbols:
                    stocks = db.query(Stock).filter(Stock.symbol.in_(symbols)).all()
                    price_map = {s.symbol: s.current_price for s in stocks}
                    for h in user_holdings:
                        if h.quantity and h.quantity > 0:
                            total_portfolio += (price_map.get(h.symbol, 0.0) or 0.0) * h.quantity
            user.portfolio_value = total_portfolio
        else:
            if action == "buy":
                if user.balance < notional:
                    raise HTTPException(status_code=400, detail="Insufficient balance")
                user.balance -= notional
                user.portfolio_value += notional
            else:
                if user.portfolio_value < notional:
                    raise HTTPException(status_code=400, detail="Insufficient holdings")
                user.balance += notional
                user.portfolio_value -= notional

        fee = 0.0
        if req.fee_bps and req.fee_bps > 0:
            fee = notional * (req.fee_bps / 10_000)
            if action == "buy":
                if user.balance < fee:
                    raise HTTPException(status_code=400, detail="Insufficient balance for fee")
                user.balance -= fee
            else:
                user.balance -= fee
        fund = db.query(GlobalFund).first()
        if not fund:
            fund = GlobalFund()
            db.add(fund)
            db.flush()
        fund.cash_balance += fee
        fund.fees_collected += fee

        price_worker.record_user_trade(user.discord_id, action, stock, req.quantity, executed_price)

        db.commit()

        return TradeResponse(
            success=True,
            message="trade_executed",
            balance=user.balance,
            portfolio_value=user.portfolio_value,
            executed_price=executed_price,
            total_cost=notional if action == "buy" else -notional,
            symbol=stock.symbol,
            quantity=req.quantity,
            mode=req.mode,
        )


@router.post("/borrow")
def borrow(req: BorrowRequest):
    with SessionLocal() as db:
        user = db.query(User).filter(User.discord_id == req.discord_id).first()
        if not user:
            user = User(discord_id=req.discord_id, username=req.discord_id)
            db.add(user)
            db.flush()

        _accrue_interest(user)

        if not user.margin_enabled:
            raise HTTPException(status_code=400, detail="Margin not enabled")
        hard_cap = 100000.0
        allowed_limit = min(hard_cap, user.margin_limit if user.margin_limit and user.margin_limit > 0 else hard_cap)
        new_loan = user.loan_balance + req.amount
        if new_loan > allowed_limit:
            raise HTTPException(status_code=400, detail="Exceeds user loan cap")
        fund = db.query(GlobalFund).first()
        if not fund:
            fund = GlobalFund()
            db.add(fund)
            db.flush()
        if fund.cash_balance < req.amount:
            raise HTTPException(status_code=400, detail="Fund has insufficient liquidity")
        user.loan_balance = new_loan
        user.balance += req.amount
        fund.cash_balance -= req.amount
        fund.total_loans_outstanding += req.amount
        db.commit()
        return {"success": True, "message": "borrowed", "balance": user.balance, "loan_balance": user.loan_balance}


@router.post("/repay")
def repay(req: RepayRequest):
    with SessionLocal() as db:
        user = db.query(User).filter(User.discord_id == req.discord_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        _accrue_interest(user)

        if req.amount > user.balance:
            raise HTTPException(status_code=400, detail="Insufficient balance to repay")
        repay_amount = min(req.amount, user.loan_balance)
        user.balance -= repay_amount
        user.loan_balance -= repay_amount
        fund = db.query(GlobalFund).first()
        if not fund:
            fund = GlobalFund()
            db.add(fund)
            db.flush()
        fund.cash_balance += repay_amount
        fund.total_loans_outstanding = max(0.0, fund.total_loans_outstanding - repay_amount)
        db.commit()
        return {"success": True, "message": "repaid", "balance": user.balance, "loan_balance": user.loan_balance}


@router.get("/{discord_id}/holdings", response_model=List[HoldingOut])
def get_holdings(discord_id: str):
    with SessionLocal() as db:
        user = db.query(User).filter(User.discord_id == discord_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        rows = db.query(Holding).filter(Holding.user_id == user.id, Holding.quantity > 0).all()
        return [HoldingOut(symbol=r.symbol, quantity=r.quantity, avg_cost=r.avg_cost) for r in rows]


@router.get("/{discord_id}/portfolio")
def get_portfolio(discord_id: str):
    with SessionLocal() as db:
        user = db.query(User).filter(User.discord_id == discord_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        _accrue_interest(user)
        db.commit()
        return {
            "balance": user.balance,
            "portfolio_value": user.portfolio_value,
            "loan_balance": user.loan_balance,
            "interest_rate_apy": user.interest_rate_apy,
            "margin_enabled": user.margin_enabled,
            "margin_limit": user.margin_limit,
        }


@router.get("/fund")
def get_fund_status():
    with SessionLocal() as db:
        fund = db.query(GlobalFund).first()
        if not fund:
            fund = GlobalFund()
            db.add(fund)
            db.flush()
            db.commit()
        return {
            "cash_balance": fund.cash_balance,
            "total_loans_outstanding": fund.total_loans_outstanding,
            "fees_collected": fund.fees_collected,
        }


@router.post("/admin/fund/deposit")
def admin_deposit(req: AdminFundDepositRequest):
    with SessionLocal() as db:
        fund = db.query(GlobalFund).first()
        if not fund:
            fund = GlobalFund()
            db.add(fund)
            db.flush()
        fund.cash_balance += req.amount
        db.commit()
        return {"success": True, "cash_balance": fund.cash_balance}


@router.post("/admin/margin")
def admin_set_margin(req: AdminMarginRequest):
    with SessionLocal() as db:
        user = db.query(User).filter(User.discord_id == req.discord_id).first()
        if not user:
            user = User(discord_id=req.discord_id, username=req.discord_id)
            db.add(user)
            db.flush()
        user.margin_enabled = req.enabled
        if req.limit is not None:
            user.margin_limit = min(100000.0, max(0.0, req.limit))
        db.commit()
        return {"success": True, "margin_enabled": user.margin_enabled, "margin_limit": user.margin_limit}


