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
MACD Crossover Strategy Backtest using Polygon Data with 5-Second Bars

This script demonstrates backtesting the MACDCrossover strategy using high-frequency
5-second bars from Polygon data feed for enhanced signal precision.

Requirements:
- Set POLYGON_API_KEY environment variable
- Polygon.io subscription for real-time equity data
"""

import asyncio
from decimal import Decimal

from nautilus_trader.adapters.polygon import PolygonDataLoader
from nautilus_trader.adapters.polygon.common.enums import PolygonMarket
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.backtest.engine import BacktestEngineConfig
from nautilus_trader.backtest.models import FillModel
from nautilus_trader.backtest.modules import FXRolloverInterestModule
from nautilus_trader.config import BacktestDataConfig
from nautilus_trader.config import BacktestRunConfig
from nautilus_trader.config import BacktestVenueConfig
from nautilus_trader.config import ImportableStrategyConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.examples.strategies.macd_crossover import MACDCrossover
from nautilus_trader.examples.strategies.macd_crossover import MACDCrossoverConfig
from nautilus_trader.model.data import BarType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.persistence.wranglers import BarDataWrangler


async def run_macd_backtest():
    """
    Run MACD crossover strategy backtest with Polygon 5-second bars.
    """
    # Configuration
    symbol = "AAPL"  # Apple Inc.
    venue = Venue("POLYGON")
    instrument_id = InstrumentId.from_str(f"{symbol}.{venue}")
    
    # 5-second bars for high-frequency MACD signals
    bar_type = BarType.from_str(f"{symbol}.{venue}-5-SECOND-LAST-EXTERNAL")
    
    print(f"🚀 MACD Crossover Strategy Backtest")
    print(f"📊 Symbol: {symbol}")
    print(f"⏱️  Bar Type: {bar_type}")
    print(f"🔄 MACD Parameters: (12, 26, 9)")
    print(f"💰 Position Size: $1000 per trade")
    print("-" * 60)

    # Strategy configuration
    strategy_config = MACDCrossoverConfig(
        instrument_id=instrument_id,
        bar_type=bar_type,
        trade_size=Decimal("10.0"),  # 10 shares per trade
        fast_ema_period=12,
        slow_ema_period=26,
        signal_period=9,
        request_bars=False,  # We'll load data directly
    )

    # Backtest venue configuration 
    venue_config = BacktestVenueConfig(
        name=venue.value,
        oms_type="HEDGING",  # Netting or Hedging
        account_type="MARGIN",  # CASH or MARGIN
        base_currency="USD",
        starting_balances=["100000 USD"],  # $100K starting capital
        fill_model=FillModel(),
    )

    # Data configuration - we'll load 5-second bars
    data_config = BacktestDataConfig(
        catalog_path=str(DataCatalog.default_path()),  # Use default catalog
        data_cls=Bar.__module__ + ":" + Bar.__name__,
        instrument_id=instrument_id,
        start_time="2024-01-01T00:00:00Z",
        end_time="2024-01-02T00:00:00Z",
    )

    # Backtest engine configuration
    config = BacktestEngineConfig(
        strategies=[
            ImportableStrategyConfig(
                strategy_path=MACDCrossover.__module__ + ":" + MACDCrossover.__name__,
                config_path=MACDCrossoverConfig.__module__ + ":" + MACDCrossoverConfig.__name__,
                config=strategy_config.model_dump(),
            )
        ],
        venues=[venue_config],
        data=[data_config],
        logging=LoggingConfig(
            log_level="INFO",
            use_pyo3=True,
        ),
    )

    # Create and setup backtest engine
    engine = BacktestEngine(config=config)

    # Load Polygon data for backtesting
    print("📥 Loading Polygon data...")
    
    # You would typically load data from Polygon here
    # For this example, we'll show the structure but note that actual data loading
    # would require implementing the Polygon data loading pipeline
    
    print("⚠️  Note: This example shows the structure for Polygon data backtesting.")
    print("   Actual data loading requires Polygon API integration and data catalog setup.")
    print("   See the Polygon adapter documentation for data loading implementation.")
    
    # Placeholder for actual data loading
    # loader = PolygonDataLoader()
    # wrangler = BarDataWrangler(bar_type=bar_type)
    # bars = await loader.load_bars(...)
    # engine.add_data(bars)

    print("\n🎯 Backtest Configuration Summary:")
    print(f"   • Strategy: MACD Crossover")
    print(f"   • Instrument: {instrument_id}")
    print(f"   • Bar Type: {bar_type}")
    print(f"   • MACD Params: ({strategy_config.fast_ema_period}, {strategy_config.slow_ema_period}, {strategy_config.signal_period})")
    print(f"   • Trade Size: {strategy_config.trade_size} shares")
    print(f"   • Starting Capital: $100,000")
    
    # Note about actual backtesting
    print("\n💡 To run actual backtests:")
    print("   1. Set up Polygon data loader and catalog")
    print("   2. Load historical 5-second bar data")
    print("   3. Run: engine.run()")
    print("   4. Analyze results with engine.trader.generate_orders_report()")


if __name__ == "__main__":
    print("MACD Crossover Strategy - Polygon 5-Second Bars Backtest")
    print("=" * 60)
    
    # Import statements that might not be available in all environments
    try:
        from nautilus_trader.persistence.catalog.parquet import DataCatalog
        from nautilus_trader.model.data import Bar
        asyncio.run(run_macd_backtest())
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("\n💡 This example requires:")
        print("   • Polygon adapter components")
        print("   • Data persistence modules")
        print("   • Historical data in the catalog")
        print("\nSee the Polygon integration documentation for setup instructions.")
    except Exception as e:
        print(f"❌ Error: {e}")
        print("\n💡 This is a template showing the structure for Polygon MACD backtesting.")
        print("   Actual implementation requires data loading pipeline setup.")