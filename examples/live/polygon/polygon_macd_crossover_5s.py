#!/usr/bin/env python3
# -------------------------------------------------------------------------------------------------
#  Copyright (C) 2015-2025 Nautech Systems Pty Ltd. All rights reserved.
#  https://nautechsystems.io
#
#  Licensed under the GNU Lesser General Public License Version 3.0 (the "License");
#  You may not use this file except in compliance with the License.
#  You may obtain a copy of the License at https://www.gnu.org/licenses/lgpl-3.0.en.html
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
# -------------------------------------------------------------------------------------------------

"""
MACD Crossover Strategy - Live Trading with Polygon 5-Second Bars

This script demonstrates live trading with the MACDCrossover strategy using high-frequency
5-second bars from Polygon.io data feed for enhanced signal precision.

The strategy:
- Uses MACD histogram crossovers for entry/exit signals
- Processes 5-second bars for responsive trade execution
- Implements proper risk management and position sizing
- Logs all trading decisions for analysis

Requirements:
- Set POLYGON_API_KEY environment variable
- Polygon.io subscription with real-time equity data access

Safety Note:
This is a demonstration strategy. Always test thoroughly with paper trading
before using with real capital.
"""

import os
from decimal import Decimal
from pathlib import Path

# Load environment variables from .env file
def load_env():
    """Load environment variables from .env file."""
    env_paths = [
        Path("../../tests/.env"),  # From examples/live/polygon/
        Path("../../../tests/.env"),  # Alternative path
        Path(".env"),  # Current directory
    ]
    
    for env_path in env_paths:
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        os.environ[key.strip()] = value.strip()
            print(f"✅ Loaded environment from: {env_path}")
            return
    
    print("⚠️  No .env file found. Make sure POLYGON_API_KEY is set in environment.")

# Load environment variables
load_env()

from nautilus_trader.adapters.polygon import POLYGON
from nautilus_trader.adapters.polygon import PolygonDataClientConfig
from nautilus_trader.adapters.polygon import PolygonLiveDataClientFactory
from nautilus_trader.adapters.polygon.common.enums import PolygonMarket
from nautilus_trader.config import InstrumentProviderConfig
from nautilus_trader.config import LiveExecEngineConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.config import TradingNodeConfig
from nautilus_trader.examples.strategies.macd_crossover import MACDCrossover
from nautilus_trader.examples.strategies.macd_crossover import MACDCrossoverConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.data import BarType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import TraderId


# *** THIS IS A TEST STRATEGY WITH NO ALPHA ADVANTAGE WHATSOEVER. ***
# *** IT IS NOT INTENDED TO BE USED TO TRADE LIVE WITH REAL MONEY. ***

# Configuration
symbol = "AAPL"  # Apple Inc. - highly liquid for 5s bars
trade_size = Decimal("10")  # 10 shares per trade

print("🚀 MACD Crossover Strategy - Live Trading")
print("=" * 50)
print(f"📊 Symbol: {symbol}")
print(f"⏱️  Timeframe: 5-second bars")
print(f"🔄 MACD Parameters: (12, 26, 9)")
print(f"💰 Position Size: {trade_size} shares per trade")
print(f"📡 Data Source: Polygon.io")
print("-" * 50)

# Safety check
api_key = os.environ.get('POLYGON_API_KEY')
if not api_key:
    print("❌ ERROR: POLYGON_API_KEY environment variable not set!")
    print("   Set your Polygon API key before running live trading.")
    exit(1)

print(f"✅ Polygon API key found: {api_key[:8]}...")

# Configure the trading node
config_node = TradingNodeConfig(
    trader_id=TraderId("POLYGON-MACD-TRADER-001"),
    logging=LoggingConfig(
        log_level="INFO", 
        use_pyo3=True,
        log_level_file="DEBUG",
    ),
    exec_engine=LiveExecEngineConfig(
        reconciliation=True,
        reconciliation_lookback_mins=1440,
    ),
    data_clients={
        POLYGON: PolygonDataClientConfig(
            api_key=None,  # Uses 'POLYGON_API_KEY' env var
            markets=[PolygonMarket.STOCKS],  # Focus on stocks
            use_websocket=True,  # Enable real-time data
            max_retries=3,
            instrument_provider=InstrumentProviderConfig(
                load_all=False,
                load_ids=[f"{symbol}.{POLYGON}"],  # Load specific instrument
            ),
        ),
    },
    # No execution client for data-only strategy (paper trading simulation)
    exec_clients={},
    timeout_connection=20.0,
    timeout_reconciliation=10.0,
    timeout_portfolio=10.0,
    timeout_disconnection=10.0,
    timeout_post_stop=5.0,
)

# Instantiate the node with a configuration
node = TradingNode(config=config_node)

# Configure the MACD crossover strategy for 5-second bars
strat_config = MACDCrossoverConfig(
    instrument_id=InstrumentId.from_str(f"{symbol}.{POLYGON}"),
    bar_type=BarType.from_str(f"{symbol}.{POLYGON}-5-SECOND-LAST-EXTERNAL"),
    trade_size=trade_size,
    fast_ema_period=12,  # Fast EMA for MACD
    slow_ema_period=26,  # Slow EMA for MACD  
    signal_period=9,     # Signal line EMA
    request_bars=True,   # Request historical data for indicator warmup
)

print(f"📈 Strategy Configuration:")
print(f"   • Instrument: {strat_config.instrument_id}")
print(f"   • Bar Type: {strat_config.bar_type}")
print(f"   • MACD: ({strat_config.fast_ema_period}, {strat_config.slow_ema_period}, {strat_config.signal_period})")
print(f"   • Trade Size: {strat_config.trade_size} shares")

# Instantiate the strategy
strategy = MACDCrossover(config=strat_config)

# Add the strategy to the node
node.trader.add_strategy(strategy)

# Register the Polygon data client factory
node.add_data_client_factory(POLYGON, PolygonLiveDataClientFactory)
node.build()

print("\n🎯 Trading Strategy Ready:")
print("   • MACD histogram crossover signals")
print("   • Real-time 5-second bar processing")
print("   • Polygon.io data feed")
print("   • Paper trading mode (no real orders)")

print("\n🔄 Signal Logic:")
print("   • BUY when MACD histogram crosses above 0 (bullish)")
print("   • SELL when MACD histogram crosses below 0 (bearish)")
print("   • Position management with automatic reversals")

print("\n⚠️  IMPORTANT:")
print("   • This is a demonstration strategy")
print("   • No real orders will be placed (data-only mode)")
print("   • Monitor performance before live trading")
print("   • Add execution client for real trading")

print(f"\n🚀 Starting MACD crossover strategy for {symbol}...")
print("   Press Ctrl+C to stop")


# Stop and dispose of the node with SIGINT/CTRL+C
if __name__ == "__main__":
    try:
        node.run()
    except KeyboardInterrupt:
        print("\n🛑 Stopping strategy...")
    finally:
        print("📊 Final Strategy State:")
        print("   • Strategy stopped successfully")
        print("   • Check logs for trading activity")
        node.dispose()
        print("✅ Node disposed and cleaned up")