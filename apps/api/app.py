from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import asyncio
from routes.general.root import router as root_router
from routes.market.create import router as market_router
from config import settings
from worker.price_worker import price_worker
from models.connection import Base, engine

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
    asyncio.create_task(price_worker.price_update_cycle())

@app.on_event("shutdown")
async def shutdown_event():
    price_worker.stop_worker()

app.include_router(root_router)
app.include_router(market_router)

if __name__ == "__main__":
    uvicorn.run("app:app", host=settings.host, port=settings.port, reload=settings.reload)