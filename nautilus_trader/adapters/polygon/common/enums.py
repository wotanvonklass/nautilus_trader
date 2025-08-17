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
Polygon enumeration types.
"""

from enum import Enum


class PolygonMarket(Enum):
    """
    Represents Polygon market types.
    """
    STOCKS = "stocks"
    FOREX = "forex" 
    CRYPTO = "crypto"
    OPTIONS = "options"
    INDICES = "indices"


class PolygonTimespan(Enum):
    """
    Represents Polygon timespan values for aggregates.
    """
    SECOND = "second"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class PolygonWebSocketChannel(Enum):
    """
    Represents Polygon WebSocket channel types.
    """
    # Trades
    TRADES = "T"
    
    # Quotes  
    QUOTES = "Q"
    
    # Aggregates (per second)
    AGGREGATES_SECOND = "A"
    
    # Aggregates (per minute) 
    AGGREGATES_MINUTE = "AM"
    
    # Aggregates (per day)
    AGGREGATES_DAY = "AD"


class PolygonAssetClass(Enum):
    """
    Represents Polygon asset classes.
    """
    STOCKS = "stocks"
    OPTIONS = "options"
    FOREX = "fx"
    CRYPTO = "crypto"
    INDICES = "indices"