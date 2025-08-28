"""
This script is used to generate fake stocks and add them to the database. 
We use OpenAI to generate the fake stocks, hopefully doesn't create duplicates.
DOCS for use is in the README.md file.
DEVELOPER: @awade12
DATE: 2025-08-28
VERSION: 1.0.0
"""

import asyncio
import random
import sys
import os
import typer
from typing import Optional, List
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, TaskID
from rich.prompt import Confirm, IntPrompt
from rich import print as rprint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import openai
from openai import OpenAI
import json

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from models.connection import SessionLocal, engine
from models.market.stocks_model import Base, Stock, Sector, LiquidityTier, VolatilityRegime
from config import settings

app = typer.Typer(help="🏦 StockyBot - AI-Powered Fake Stock Generator")
console = Console()

client = OpenAI(api_key=settings.openai_api_key)

Base.metadata.create_all(bind=engine)

def get_existing_symbols(db: Session) -> set:
    return {stock.symbol for stock in db.query(Stock.symbol).all()}

def generate_stock_data_with_ai(num_stocks: int, existing_symbols: set) -> List[dict]:
    
    sectors = [sector.value for sector in Sector]
    liquidity_tiers = [tier.value for tier in LiquidityTier]
    
    prompt = f"""Generate {num_stocks} fake stock entries with realistic data. Each stock should have:
    
    Requirements:
    - symbol: 3-5 character unique stock ticker (avoid these existing ones: {list(existing_symbols)[:20] if existing_symbols else 'none'})
    - name: Creative but realistic company name
    - sector: Choose from {sectors}
    - current_price: Reasonable stock price ($1-$5000)
    - market_cap: Realistic market cap based on price
    - pe_ratio: Realistic P/E ratio (5-50, can be null for some)
    - eps: Earnings per share
    - dividend_yield: 0-8% (most should be 0-3%)
    - beta: 0.5-2.5 (most around 1.0)
    - sub_sector: Specific industry within the sector
    - industry_classification: More specific classification
    
    Make the companies creative and diverse. Include tech startups, established companies, meme stocks, etc.
    
    Return as a JSON array with this exact structure:
    [
        {{
            "symbol": "AAPL",
            "name": "Apple Inc.",
            "sector": "tech",
            "current_price": 150.25,
            "market_cap": 2500000000000,
            "pe_ratio": 25.5,
            "eps": 6.05,
            "dividend_yield": 0.5,
            "beta": 1.2,
            "sub_sector": "consumer_electronics",
            "industry_classification": "Technology Hardware"
        }}
    ]
    """
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a financial data generator. Return only valid JSON."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=4000,
            temperature=0.8
        )
        
        content = response.choices[0].message.content.strip()
        
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]
            
        stocks_data = json.loads(content)
        return stocks_data
        
    except Exception as e:
        console.print(f"[bold red]Error generating stocks with AI: {e}[/bold red]")
        return []

def create_stock_from_data(stock_data: dict) -> Stock:
    return Stock(
        symbol=stock_data['symbol'].upper(),
        name=stock_data['name'],
        sector=Sector(str(stock_data['sector']).lower()),
        current_price=float(stock_data['current_price']),
        previous_close=float(stock_data['current_price']) * random.uniform(0.95, 1.05),
        daily_high=float(stock_data['current_price']) * random.uniform(1.0, 1.05),
        daily_low=float(stock_data['current_price']) * random.uniform(0.95, 1.0),
        open_price=float(stock_data['current_price']) * random.uniform(0.98, 1.02),
        market_cap=float(stock_data.get('market_cap', 0)),
        volume=random.randint(100000, 10000000),
        avg_volume_30d=random.randint(500000, 5000000),
        liquidity_tier=random.choice(list(LiquidityTier)),
        pe_ratio=stock_data.get('pe_ratio'),
        eps=stock_data.get('eps'),
        dividend_yield=stock_data.get('dividend_yield', 0.0),
        beta=stock_data.get('beta', 1.0),
        sub_sector=stock_data.get('sub_sector'),
        industry_classification=stock_data.get('industry_classification'),
        volatility_regime=VolatilityRegime.NORMAL,
        base_drift=random.uniform(-0.002, 0.002),
        global_economy_weight=random.uniform(0.3, 0.7),
        sector_weight=random.uniform(0.2, 0.4),
        idiosyncratic_weight=random.uniform(0.1, 0.3),
        prediction_confidence=random.uniform(0.3, 0.8),
        risk_score=random.uniform(0.5, 2.0),
        news_sentiment_score=random.uniform(-0.5, 0.5),
        social_sentiment_score=random.uniform(-0.3, 0.3),
        data_quality_score=random.uniform(0.8, 1.0),
        data_source_reliability=random.uniform(0.9, 1.0)
    )

@app.command()
def create(
    num_stocks: int = typer.Argument(help="Number of stocks to generate"),
    batch_size: int = typer.Option(10, "--batch", "-b", help="Batch size for AI generation"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation prompts")
):    
    if not settings.openai_api_key:
        console.print("[bold red]❌ OpenAI API key not found in environment![/bold red]")
        console.print("Please set OPENAI_API_KEY in your .env file")
        return
    
    console.print(Panel.fit(
        f"[bold cyan]AI Stock Generator[/bold cyan]\n"
        f"Generating [bold yellow]{num_stocks}[/bold yellow] unique fake stocks\n"
        f"Batch size: [bold blue]{batch_size}[/bold blue]",
        title="StockyBot"
    ))
    
    if not force:
        if not Confirm.ask(f"Generate {num_stocks} fake stocks?"):
            console.print("[yellow]Operation cancelled.[/yellow]")
            return
    
    db = SessionLocal()
    try:
        existing_symbols = get_existing_symbols(db)
        console.print(f"[dim]Found {len(existing_symbols)} existing stocks in database[/dim]")
        
        created_stocks = []
        skipped_count = 0
        
        with Progress() as progress:
            task = progress.add_task("[cyan]Generating stocks...", total=num_stocks)
            

            remaining = num_stocks
            while remaining > 0:
                current_batch = min(batch_size, remaining)
                

                stock_data_list = generate_stock_data_with_ai(current_batch, existing_symbols)
                
                if not stock_data_list:
                    console.print("[bold red]Failed to generate stock data. Stopping.[/bold red]")
                    break
                

                for stock_data in stock_data_list:
                    symbol = stock_data['symbol'].upper()
                    

                    if symbol in existing_symbols:
                        skipped_count += 1
                        console.print(f"[yellow]⚠️  Symbol {symbol} already exists, skipping...[/yellow]")
                        continue
                    
                    try:

                        stock = create_stock_from_data(stock_data)
                        

                        db.add(stock)
                        db.commit()
                        

                        created_stocks.append(stock)
                        existing_symbols.add(symbol)
                        
                        console.print(f"[green]✅ Created: {symbol} - {stock.name}[/green]")
                        
                    except IntegrityError:
                        db.rollback()
                        skipped_count += 1
                        console.print(f"[yellow]⚠️  Duplicate detected: {symbol}, skipping...[/yellow]")
                    except Exception as e:
                        db.rollback()
                        console.print(f"[red]❌ Error creating {symbol}: {e}[/red]")
                    
                    progress.update(task, advance=1)
                    remaining -= 1
                    
                    if remaining <= 0:
                        break
        

        console.print(Panel.fit(
            f"[bold green]✅ Success![/bold green]\n"
            f"Created: [bold blue]{len(created_stocks)}[/bold blue] stocks\n"
            f"Skipped: [bold yellow]{skipped_count}[/bold yellow] duplicates\n"
            f"Total in DB: [bold cyan]{len(existing_symbols)}[/bold cyan] stocks",
            title="Results"
        ))
        

        if created_stocks:
            display_stocks(created_stocks[:10])
            
    except Exception as e:
        console.print(f"[bold red]❌ Database error: {e}[/bold red]")
    finally:
        db.close()

@app.command(name="list")
def list_stocks(
    limit: int = typer.Option(20, "--limit", "-l", help="Number of stocks to display"),
    sector: Optional[str] = typer.Option(None, "--sector", "-s", help="Filter by sector")
):

    db = SessionLocal()
    try:
        query = db.query(Stock)
        
        if sector is not None:
            try:
                sector_str = str(sector).lower() if sector else None
                if sector_str:
                    sector_enum = Sector(sector_str)
                    query = query.filter(Stock.sector == sector_enum)
            except ValueError:
                console.print(f"[red]Invalid sector: {sector}[/red]")
                console.print(f"Valid sectors: {[s.value for s in Sector]}")
                return
        
        stocks = query.limit(limit).all()
        
        if not stocks:
            console.print("[yellow]No stocks found in database.[/yellow]")
            return
        
        display_stocks(stocks)
        
    finally:
        db.close()

@app.command()
def clear(
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation")
):

    if not force:
        if not Confirm.ask("[bold red]Are you sure you want to delete ALL stocks?"):
            console.print("[yellow]Operation cancelled.[/yellow]")
            return
    
    db = SessionLocal()
    try:
        count = db.query(Stock).count()
        db.query(Stock).delete()
        db.commit()
        
        console.print(f"[bold red]🗑️  Deleted {count} stocks from database[/bold red]")
        
    finally:
        db.close()

@app.command()
def stats():

    db = SessionLocal()
    try:
        total_stocks = db.query(Stock).count()
        
        if total_stocks == 0:
            console.print("[yellow]No stocks in database.[/yellow]")
            return
        

        sector_stats = {}
        for sector in Sector:
            count = db.query(Stock).filter(Stock.sector == sector).count()
            if count > 0:
                sector_stats[sector.value] = count
        

        min_price = db.query(Stock.current_price).order_by(Stock.current_price.asc()).first()[0]
        max_price = db.query(Stock.current_price).order_by(Stock.current_price.desc()).first()[0]
        

        stats_table = Table(title="📊 Database Statistics")
        stats_table.add_column("Metric", style="cyan")
        stats_table.add_column("Value", style="yellow")
        
        stats_table.add_row("Total Stocks", str(total_stocks))
        stats_table.add_row("Price Range", f"${min_price:.2f} - ${max_price:.2f}")
        
        for sector, count in sector_stats.items():
            stats_table.add_row(f"{sector.title()} Sector", str(count))
        
        console.print(stats_table)
        
    finally:
        db.close()

def display_stocks(stocks: List[Stock]):

    table = Table(title="🏦 Stocks")
    table.add_column("Symbol", style="bold cyan")
    table.add_column("Name", style="white", max_width=30)
    table.add_column("Sector", style="green")
    table.add_column("Price", style="yellow", justify="right")
    table.add_column("Market Cap", style="blue", justify="right")
    table.add_column("P/E", style="magenta", justify="right")
    
    for stock in stocks:
        market_cap_str = f"${stock.market_cap/1e9:.1f}B" if stock.market_cap > 1e9 else f"${stock.market_cap/1e6:.1f}M"
        pe_str = f"{stock.pe_ratio:.1f}" if stock.pe_ratio else "N/A"
        
        table.add_row(
            stock.symbol,
            stock.name,
            stock.sector.value.title(),
            f"${stock.current_price:.2f}",
            market_cap_str,
            pe_str
        )
    
    console.print(table)

if __name__ == "__main__":
    app()
