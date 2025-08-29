from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import asyncio
from routes.general.root import router as root_router
from routes.market.stocks import router as stocks_router
from routes.market.trades import router as trades_router

from config import settings
from worker.price_worker import price_worker
from config import settings
from models.connection import Base, engine
from models.discord import user_model
from models.discord import holding_model
from models.market import global_fund_model

Base.metadata.create_all(bind=engine)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    if settings.run_price_worker:
        price_worker.is_running = True
        asyncio.create_task(price_worker.price_update_cycle())

@app.on_event("shutdown")
async def shutdown_event():
    if settings.run_price_worker:
        price_worker.is_running = False

app.include_router(root_router)
app.include_router(stocks_router)
app.include_router(trades_router)


if __name__ == "__main__":
    uvicorn.run("app:app", host=settings.host, port=settings.port, reload=settings.reload)