# Polygon Adapter Examples

This directory contains examples for using the Polygon.io adapter with NautilusTrader.

## Prerequisites

1. **Install the Polygon Python client:**
   ```bash
   pip install polygon-api-client
   ```

2. **Get a Polygon API key:**
   - Sign up at [polygon.io](https://polygon.io/)
   - Get your API key from the dashboard
   - Free tier includes delayed data and limited requests

3. **Set environment variable:**
   ```bash
   export POLYGON_API_KEY="your_api_key_here"
   ```

## Examples

### polygon_ema_cross.py

A data-only EMA crossover strategy using Polygon stock data.

**Features:**
- Real-time stock data via WebSocket
- Historical bar requests via REST API
- EMA crossover signals (no actual trading)
- AAPL stock as example symbol

**Usage:**
```bash
cd examples/live/polygon
python polygon_ema_cross.py
```

**Configuration:**
- Symbol: AAPL (Apple Inc.)
- Data feed: Real-time WebSocket + historical REST
- Timeframe: 1-minute bars
- Execution: Data-only (no execution client)

## Polygon Adapter Features

### Supported Data Types
- ✅ Trade ticks (WebSocket)
- ✅ Quote ticks (WebSocket) 
- ✅ Bars/Aggregates (WebSocket + REST)
- ✅ Historical bars (REST API)

### Supported Markets
- ✅ Stocks (US equities)
- 🚧 Forex (planned)
- 🚧 Crypto (planned)
- 🚧 Options (planned)

### Rate Limits
- Free tier: Limited requests per minute
- Delayed data: 15-minute delay for real-time feeds
- For live trading: Consider upgrading to a paid plan

## Configuration Options

```python
PolygonDataClientConfig(
    api_key=None,  # Uses POLYGON_API_KEY env var
    markets=[PolygonMarket.STOCKS],  # Markets to enable
    use_websocket=True,  # Enable real-time WebSocket
    max_retries=3,  # API retry attempts
)
```

## Notes

- This is a **data-only** adapter - no execution/trading capabilities
- Use mock execution clients for strategy testing
- Free tier has rate limits and delayed data
- For production use, consider Polygon's paid plans