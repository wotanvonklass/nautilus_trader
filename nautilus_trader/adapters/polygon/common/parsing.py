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
Polygon data parsing utilities.
"""

from decimal import Decimal
from typing import Any, Dict, Optional

import pandas as pd

from nautilus_trader.adapters.polygon.common.enums import PolygonTimespan
from nautilus_trader.core.datetime import millis_to_nanos
from nautilus_trader.core.datetime import nanos_to_millis
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarSpecification
from nautilus_trader.model.data import BarType
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.data import TradeTick
from nautilus_trader.model.enums import AggressorSide
from nautilus_trader.model.enums import BarAggregation
from nautilus_trader.model.enums import PriceType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.objects import Price
from nautilus_trader.model.objects import Quantity


def parse_trade_message(msg: Dict[str, Any], instrument_id: InstrumentId) -> TradeTick:
    """
    Parse a Polygon trade message into a TradeTick.
    
    Parameters
    ----------
    msg : dict
        The Polygon trade message.
    instrument_id : InstrumentId
        The instrument ID.
        
    Returns
    -------
    TradeTick
    """
    # Polygon trade message format:
    # {
    #   "ev": "T",        # Event type
    #   "sym": "AAPL",    # Symbol
    #   "i": "12345",     # Trade ID
    #   "x": 4,           # Exchange ID
    #   "p": 150.25,      # Price
    #   "s": 100,         # Size
    #   "c": [1, 12],     # Conditions
    #   "t": 1234567890123 # Timestamp (Unix milliseconds)
    # }
    
    price = Price.from_str(str(msg["p"]))
    size = Quantity.from_int(int(msg["s"]))
    ts_event = millis_to_nanos(int(msg["t"]))  # Convert from milliseconds to nanoseconds
    
    # Extract trade ID if available
    trade_id = str(msg.get("i", ""))
    
    return TradeTick(
        instrument_id=instrument_id,
        price=price,
        size=size,
        aggressor_side=AggressorSide.NO_AGGRESSOR,  # Polygon doesn't provide this
        trade_id=trade_id,
        ts_event=ts_event,
        ts_init=ts_event,
    )


def parse_quote_message(msg: Dict[str, Any], instrument_id: InstrumentId) -> QuoteTick:
    """
    Parse a Polygon quote message into a QuoteTick.
    
    Parameters
    ----------
    msg : dict
        The Polygon quote message.
    instrument_id : InstrumentId
        The instrument ID.
        
    Returns
    -------
    QuoteTick
    """
    # Polygon quote message format:
    # {
    #   "ev": "Q",        # Event type
    #   "sym": "AAPL",    # Symbol
    #   "bx": 4,          # Bid exchange ID
    #   "bp": 150.24,     # Bid price
    #   "bs": 200,        # Bid size
    #   "ax": 7,          # Ask exchange ID
    #   "ap": 150.26,     # Ask price
    #   "as": 300,        # Ask size
    #   "c": [1],         # Conditions
    #   "t": 1234567890123 # Timestamp (Unix milliseconds)
    # }
    
    bid_price = Price.from_str(str(msg["bp"]))
    ask_price = Price.from_str(str(msg["ap"]))
    bid_size = Quantity.from_int(int(msg["bs"]))
    ask_size = Quantity.from_int(int(msg["as"]))
    ts_event = millis_to_nanos(int(msg["t"]))  # Convert from milliseconds to nanoseconds
    
    return QuoteTick(
        instrument_id=instrument_id,
        bid_price=bid_price,
        ask_price=ask_price,
        bid_size=bid_size,
        ask_size=ask_size,
        ts_event=ts_event,
        ts_init=ts_event,
    )


def parse_aggregate_message(msg: Dict[str, Any], instrument_id: InstrumentId, bar_type: BarType) -> Bar:
    """
    Parse a Polygon aggregate message into a Bar.
    
    Parameters
    ----------
    msg : dict
        The Polygon aggregate message.
    instrument_id : InstrumentId
        The instrument ID.
    bar_type : BarType
        The bar type specification.
        
    Returns
    -------
    Bar
    """
    # Polygon aggregate message format:
    # {
    #   "ev": "A",        # Event type (A=second, AM=minute)
    #   "sym": "AAPL",    # Symbol
    #   "v": 12000,       # Volume
    #   "av": 15000000,   # Accumulated volume
    #   "op": 150.25,     # Open price
    #   "vw": 150.27,     # Volume weighted average price
    #   "o": 150.20,      # Open price (same as op)
    #   "c": 150.30,      # Close price
    #   "h": 150.35,      # High price
    #   "l": 150.15,      # Low price
    #   "a": 150.31,      # After-hours close price (if applicable)
    #   "z": 150.29,      # Previous close price
    #   "s": 1234567890123, # Start timestamp (Unix milliseconds)
    #   "e": 1234567950123  # End timestamp (Unix milliseconds)
    # }
    
    open_price = Price.from_str(str(msg["o"]))
    high_price = Price.from_str(str(msg["h"]))
    low_price = Price.from_str(str(msg["l"]))
    close_price = Price.from_str(str(msg["c"]))
    volume = Quantity.from_int(int(msg["v"]))
    
    # Polygon timestamps are in milliseconds, convert to nanoseconds
    ts_event = millis_to_nanos(int(msg["e"]))
    ts_init = ts_event
    
    return Bar(
        bar_type=bar_type,
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
        ts_event=ts_event,
        ts_init=ts_init,
    )


def polygon_timespan_to_bar_spec(timespan: str, multiplier: int) -> BarSpecification:
    """
    Convert Polygon timespan to NautilusTrader BarSpecification.
    
    Parameters
    ----------
    timespan : str
        The Polygon timespan (minute, hour, day, etc.).
    multiplier : int
        The timespan multiplier.
        
    Returns
    -------
    BarSpecification
    """
    # Convert Polygon timespan to BarStep
    timespan_map = {
        "second": (1, "SECOND"),
        "minute": (60, "SECOND"), 
        "hour": (3600, "SECOND"),
        "day": (86400, "SECOND"),
        "week": (604800, "SECOND"),
        "month": (2592000, "SECOND"),  # Approximate
    }
    
    if timespan not in timespan_map:
        raise ValueError(f"Unsupported timespan: {timespan}")
    
    base_seconds, _ = timespan_map[timespan]
    step = base_seconds * multiplier
    
    return BarSpecification(
        step=step,
        aggregation=BarAggregation.LAST,
        price_type=PriceType.LAST,
    )


def parse_polygon_symbol(symbol: str, market: str = "stocks") -> str:
    """
    Parse Polygon symbol format to NautilusTrader format.
    
    Parameters
    ----------
    symbol : str
        The Polygon symbol (e.g., "AAPL", "BTC-USD", "EUR/USD").
    market : str, default "stocks"
        The market type.
        
    Returns
    -------
    str
        The normalized symbol for NautilusTrader.
    """
    # For stocks, use symbol as-is
    if market == "stocks":
        return symbol.upper()
    
    # For crypto, convert BTC-USD to BTCUSD format
    elif market == "crypto":
        return symbol.replace("-", "").upper()
    
    # For forex, convert EUR/USD to EURUSD format  
    elif market == "forex":
        return symbol.replace("/", "").upper()
    
    else:
        return symbol.upper()