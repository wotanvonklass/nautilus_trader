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
from nautilus_trader.examples.strategies.ema_cross import EMACross
from nautilus_trader.examples.strategies.ema_cross import EMACrossConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.data import BarType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import TraderId


# *** THIS IS A TEST STRATEGY WITH NO ALPHA ADVANTAGE WHATSOEVER. ***
# *** IT IS NOT INTENDED TO BE USED TO TRADE LIVE WITH REAL MONEY. ***

# Stock symbol for data testing
symbol = "AAPL"
trade_size = Decimal("10")

# Configure the trading node
config_node = TradingNodeConfig(
    trader_id=TraderId("POLYGON-TESTER-001"),
    logging=LoggingConfig(log_level="INFO", use_pyo3=True),
    exec_engine=LiveExecEngineConfig(
        reconciliation=True,
        reconciliation_lookback_mins=1440,
    ),
    data_clients={
        POLYGON: PolygonDataClientConfig(
            api_key=None,  # 'POLYGON_API_KEY' env var
            markets=[PolygonMarket.STOCKS],  # Focus on stocks
            use_websocket=True,  # Enable real-time data
            max_retries=3,
            instrument_provider=InstrumentProviderConfig(
                load_all=False,
                load_ids=[f"{symbol}.POLYGON"],  # Load specific instrument
            ),
        ),
    },
    # No execution client for data-only testing
    exec_clients={},
    timeout_connection=20.0,
    timeout_reconciliation=10.0,
    timeout_portfolio=10.0,
    timeout_disconnection=10.0,
    timeout_post_stop=5.0,
)

# Instantiate the node with a configuration
node = TradingNode(config=config_node)

# Configure your strategy for 1-minute bars
strat_config = EMACrossConfig(
    instrument_id=InstrumentId.from_str(f"{symbol}.POLYGON"),
    bar_type=BarType.from_str(f"{symbol}.POLYGON-1-MINUTE-LAST-EXTERNAL"),
    fast_ema_period=10,
    slow_ema_period=20,
    trade_size=trade_size,
    order_id_tag="001",
    request_bars=True,  # Request historical data
)

# Instantiate your strategy
strategy = EMACross(config=strat_config)

# Add your strategies and modules
node.trader.add_strategy(strategy)

# Register your client factories with the node
node.add_data_client_factory(POLYGON, PolygonLiveDataClientFactory)
node.build()


# Stop and dispose of the node with SIGINT/CTRL+C
if __name__ == "__main__":
    try:
        node.run()
    finally:
        node.dispose()