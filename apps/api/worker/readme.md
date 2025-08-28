# Stock Price Simulation Worker

This worker handles real-time stock price simulation for the fake stock market.

## Features

- **Real-time Price Updates**: Updates stock prices every 10 seconds
- **Community-Driven Economy**: Global economy index based on trading activity
- **Sector Indices**: Each sector inherits global drift plus sector-specific noise
- **Volatility Regimes**: Dynamic volatility switching (calm/normal/turbulent)
- **Mean Reversion**: Soft bands to prevent runaway prices
- **Price Floors**: Minimum price protection
- **Event System**: Simulated events that affect market behavior

## Market Signals Tracked

- Total trade count
- Total volume
- Unique traders
- Net buy vs sell flow
- Command rate (engagement)
- Cash hoarding vs invested ratio

## Price Engine

Base: Random walk with drift + volatility regimes
- drift(ticker) = f(global_index, sector_index, event_effects)
- volatility switches between calm/normal/turbulent based on recent variance
- soft bands for mean reversion to avoid runaway prices
- floors for price (no delist in v1)
