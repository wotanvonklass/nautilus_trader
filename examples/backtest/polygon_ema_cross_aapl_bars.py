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

import time
from decimal import Decimal

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.backtest.engine import BacktestEngineConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.config import RiskEngineConfig
from nautilus_trader.examples.strategies.ema_cross import EMACross
from nautilus_trader.examples.strategies.ema_cross import EMACrossConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import AccountType
from nautilus_trader.model.enums import OmsType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Symbol
from nautilus_trader.model.identifiers import TraderId
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.objects import Money
from nautilus_trader.model.objects import Price
from nautilus_trader.model.objects import Quantity
from nautilus_trader.test_kit.providers import TestInstrumentProvider


def generate_sample_aapl_bars(bar_type: BarType, num_bars: int = 1000) -> list[Bar]:
    """
    Generate sample AAPL-like bar data for backtesting.
    """
    import random
    random.seed(42)  # For reproducible results
    
    bars = []
    base_price = 150.0  # Starting price
    ts_start = 1672531200000000000  # Jan 1, 2023 in nanoseconds
    
    for i in range(num_bars):
        # Create some realistic price movement
        price_change = random.uniform(-2.0, 2.0)
        base_price = max(100.0, base_price + price_change)  # Keep price reasonable
        
        # Generate OHLC data
        open_price = base_price
        high_price = open_price + random.uniform(0, 3.0)
        low_price = open_price - random.uniform(0, 3.0)
        close_price = low_price + random.uniform(0, high_price - low_price)
        volume = random.randint(1000000, 10000000)  # 1M to 10M volume
        
        # Create timestamp (1 minute intervals)
        ts_event = ts_start + (i * 60 * 1_000_000_000)  # 60 seconds in nanoseconds
        
        bar = Bar(
            bar_type=bar_type,
            open=Price.from_str(f"{open_price:.2f}"),
            high=Price.from_str(f"{high_price:.2f}"),
            low=Price.from_str(f"{low_price:.2f}"),
            close=Price.from_str(f"{close_price:.2f}"),
            volume=Quantity.from_int(volume),
            ts_event=ts_event,
            ts_init=ts_event,
        )
        bars.append(bar)
        
        # Update base price for next bar
        base_price = close_price
    
    return bars


if __name__ == "__main__":
    # *** THIS IS A TEST STRATEGY WITH NO ALPHA ADVANTAGE WHATSOEVER. ***
    # *** IT IS NOT INTENDED TO BE USED TO TRADE LIVE WITH REAL MONEY. ***
    
    # Configure backtest engine
    config = BacktestEngineConfig(
        trader_id=TraderId("BACKTESTER-001"),
        logging=LoggingConfig(log_level="INFO"),
        risk_engine=RiskEngineConfig(bypass=True),
    )

    # Build the backtest engine
    engine = BacktestEngine(config=config)

    # Add a trading venue
    POLYGON = Venue("POLYGON")
    engine.add_venue(
        venue=POLYGON,
        oms_type=OmsType.NETTING,
        account_type=AccountType.CASH,
        base_currency=USD,
        starting_balances=[Money(1_000_000.0, USD)],
    )

    # Create AAPL instrument
    instrument_id = InstrumentId(symbol=Symbol("AAPL"), venue=POLYGON)
    instrument = TestInstrumentProvider.equity(symbol="AAPL", venue="POLYGON")
    engine.add_instrument(instrument)

    # Generate sample bar data for backtesting
    bar_type = BarType.from_str(f"{instrument_id}-1-MINUTE-LAST-EXTERNAL")
    bars = generate_sample_aapl_bars(bar_type, num_bars=2000)
    
    print(f"Generated {len(bars)} sample bars for backtesting")
    engine.add_data(bars)

    # Configure your strategy
    strategy_config = EMACrossConfig(
        instrument_id=instrument_id,
        bar_type=BarType.from_str(f"{instrument_id}-1-MINUTE-LAST-EXTERNAL"),
        trade_size=Decimal(100),
        fast_ema_period=10,
        slow_ema_period=20,
        order_id_tag="001",
    )

    # Instantiate and add your strategy
    strategy = EMACross(config=strategy_config)
    engine.add_strategy(strategy=strategy)

    time.sleep(0.1)
    input("Press Enter to continue...")

    # Run the engine (from start to end of data)
    engine.run()

    # View reports
    print("\n" + "="*50 + " ACCOUNT REPORT " + "="*50)
    print(engine.trader.generate_account_report(POLYGON))
    print("\n" + "="*50 + " ORDER FILLS REPORT " + "="*47)
    print(engine.trader.generate_order_fills_report())
    print("\n" + "="*50 + " POSITIONS REPORT " + "="*48)
    print(engine.trader.generate_positions_report())

    # For repeated backtest runs make sure to reset the engine
    engine.reset()

    # Good practice to dispose of the object
    engine.dispose()