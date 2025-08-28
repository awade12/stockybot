# stock bot - no name yet 


-> purpose: just bored, discord has a easy api, not many stocks bots out there like what i want to do.


-> features:

- fake stock market
    - starting stock market (10000 stocks) ui will be a pain in discord but we can do it. (there will be a website with the full stocks)

    - starting captial will be for each user $100,000

    - realist stock market - ups and downs, based on trends (like a real stock market, influced by the global economy - which is all the comminuties the discord bot is in, so staring out its going to be great but once we are in tons of servers, the global economy will affect the stock market,etc and maybe some ai lol)

    - fake stocks - why? legal reasons, i konw there is nothing bad but one i dotn want to rely on other apis - we can make our own api for the stocks easier and free and faster, we dont have to worry about trademarks or anything like that. 

    opitoions to buy? 

    stocks first - cyrpto and other stuff later

-
-> what is stock bot:
- game in discord where users trade fake tickers with starting capital
- prices are simulated and influenced by discord community activity
- same global market across all guilds, but guild activity nudges the economy

-> market model (community-driven):
- signals we track per time window (e.g., 10s):
    - total trade count, total volume, unique traders
    - net buy vs sell (flow), win/loss ratio, avg holding time
    - command rate (engagement), cash hoarding vs invested ratio
- global economy index computed from signals (smoothing + caps)
- sector indices (tech/energy/etc) inherit part of global drift + sector noise
- tickers inherit sector + idiosyncratic components (weights configurable)

-> price engine (v1):
- base: random walk with drift + volatility regimes
- drift(ticker) = f(global_index, sector_index, event_effects)
- volatility switches between calm/normal/turbulent based on recent variance
- soft bands for mean reversion to avoid runaway prices
- floors for price (no delist in v1), optional circuit breakers later

-> liquidity, spread, and slippage:
- per-ticker liquidity score from market cap tier
- quoted spread widens when volatility is high or activity is low
- trade price impact grows nonlinearly with order size vs liquidity
- large orders may partially fill across ticks

-> buy/sell mechanics:
- order types: market, limit
- time-in-force: IOC (fill what you can now), Day (good for N ticks)
- partial fills allowed; remaining quantity stays open (Day)
- small per-trade fee (configurable), optional maker/taker later
- user cooldown between trades to reduce spam (e.g., 1–3s)

-> sessions and hours:
- v1: 24/7 continuous market for simplicity
- optional future: sessions per day with open/close auctions
- event windows can temporarily boost or dampen volatility

-> events and news (simulated):
- scheduled events (earnings-like), random shocks, sector rotations
- each event has duration, magnitude, and decay curve
- events stack additively with caps to avoid extremes

-> progression and rewards:
- daily login bonus (streak multiplier)
- achievements for milestones (first trade, first 10% gain, etc)
- leaderboards per guild and global (P/L and equity)

-> tunables (initial defaults):
- tick interval: 10s
- base drift per tick: 0.00% to 0.02% (randomized)
- vol regimes: calm 0.2x, normal 1x, turbulent 2–3x
- trade fee: 0.05% per filled notional
- user cooldown: 2s
- limit order expiry (Day): 5 minutes
- liquidity tiers: blue-chip, mid, meme (affect slippage/spread)

-> data/retention:
- candle granularity: 10s internal, aggregate to 1m/5m for charts
- keep order/fill history for 30 days (configurable)
- snapshot leaderboards hourly

-> fairness and anti-abuse:
- per-user and per-guild rate limits
- detect coordinated wash trading (self-fills, rapid flips, zero P/L churn)
- cap single-trade notional vs account equity
- audit log for admin actions and economy parameter changes