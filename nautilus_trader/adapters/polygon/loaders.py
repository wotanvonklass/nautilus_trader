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
Polygon historical data loaders for backtesting.
"""

import hashlib
import pickle
import time
from pathlib import Path
from typing import List, Optional, Union
from datetime import datetime, date

import pandas as pd
from polygon import RESTClient

from nautilus_trader.adapters.polygon.common.credentials import PolygonCredentials
from nautilus_trader.adapters.polygon.common.parsing import parse_aggregate_message
from nautilus_trader.core.datetime import dt_to_unix_nanos
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarType
from nautilus_trader.model.data import TradeTick
from nautilus_trader.model.identifiers import InstrumentId


class PolygonDataLoader:
    """
    Provides a data loader for Polygon.io historical market data with file-based caching.
    
    This loader can fetch historical bars and trades from Polygon's REST API
    for use in backtesting with NautilusTrader. Data is cached locally to avoid
    redundant API calls.
    
    Parameters
    ----------
    client : RESTClient, optional
        The Polygon REST client. If not provided, will create one using environment credentials.
    cache_dir : str, optional
        Directory for caching downloaded data. Default is ".nautilus_cache/polygon".
    ttl_hours : int, optional
        Time-to-live for cached data in hours based on last access. Default is 24 hours.
    """

    def __init__(
        self, 
        client: Optional[RESTClient] = None,
        cache_dir: str = ".nautilus_cache/polygon",
        ttl_hours: int = 24,
    ) -> None:
        if client is None:
            credentials = PolygonCredentials.from_env()
            self._client = RESTClient(api_key=credentials.api_key)
        else:
            self._client = client
        
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._ttl_seconds = ttl_hours * 3600

    def _get_cache_key(self, symbol: str, start: str, end: str, data_type: str, **kwargs) -> str:
        """Generate cache key from request parameters."""
        key_parts = [symbol, start, end, data_type]
        key_parts.extend(f"{k}_{v}" for k, v in sorted(kwargs.items()))
        key_string = "_".join(str(part) for part in key_parts)
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _get_cache_path(self, cache_key: str) -> Path:
        """Get cache file path for a given cache key."""
        return self._cache_dir / f"{cache_key}.pkl"
    
    def _is_cache_valid(self, cache_path: Path) -> bool:
        """Check if cache file exists and is within TTL based on last access."""
        if not cache_path.exists():
            return False
        
        try:
            with open(cache_path, 'rb') as f:
                cached_data = pickle.load(f)
            
            last_access = cached_data.get('last_access', 0)
            return (time.time() - last_access) < self._ttl_seconds
        except (pickle.PickleError, KeyError):
            return False
    
    def _load_from_cache(self, cache_path: Path):
        """Load data from cache and update access time."""
        with open(cache_path, 'rb') as f:
            cached_data = pickle.load(f)
        
        # Update access time and re-save
        cached_data['last_access'] = time.time()
        with open(cache_path, 'wb') as f:
            pickle.dump(cached_data, f)
        
        return cached_data['data']
    
    def _save_to_cache(self, data, cache_path: Path):
        """Save data to cache with current access time."""
        cached_data = {
            'data': data,
            'last_access': time.time()
        }
        with open(cache_path, 'wb') as f:
            pickle.dump(cached_data, f)

    def load_bars(
        self,
        instrument_id: InstrumentId,
        bar_type: BarType,
        start: Union[str, date, datetime],
        end: Union[str, date, datetime],
        limit: Optional[int] = None,
    ) -> List[Bar]:
        """
        Load historical bars from Polygon with caching.
        
        Parameters
        ----------
        instrument_id : InstrumentId
            The instrument ID to load bars for.
        bar_type : BarType
            The bar type specification.
        start : str, date, or datetime
            The start date for historical data.
        end : str, date, or datetime
            The end date for historical data.
        limit : int, optional
            The maximum number of bars to return.
            
        Returns
        -------
        list[Bar]
            The loaded historical bars.
        """
        symbol = str(instrument_id.symbol)
        
        # Convert dates to string format
        if isinstance(start, (date, datetime)):
            start_str = start.strftime("%Y-%m-%d")
        else:
            start_str = start
            
        if isinstance(end, (date, datetime)):
            end_str = end.strftime("%Y-%m-%d")
        else:
            end_str = end

        # Generate cache key
        cache_key = self._get_cache_key(
            symbol=symbol,
            start=start_str,
            end=end_str,
            data_type="bars",
            bar_type=str(bar_type),
            limit=limit or 50000,
        )
        cache_path = self._get_cache_path(cache_key)

        # Try cache first
        if self._is_cache_valid(cache_path):
            return self._load_from_cache(cache_path)

        try:
            # Get historical aggregates from Polygon
            aggs = list(self._client.list_aggs(
                ticker=symbol,
                multiplier=1,
                timespan="minute",  # Start with minute bars
                from_=start_str,
                to=end_str,
                limit=limit or 50000,  # Default limit
            ))
            
            # Convert to NautilusTrader bars
            bars = []
            for agg in aggs:
                # Convert Polygon agg to message format
                msg = {
                    "o": agg.open,
                    "h": agg.high,
                    "l": agg.low,
                    "c": agg.close,
                    "v": agg.volume,
                    "e": agg.timestamp,  # Polygon timestamps are in milliseconds
                }
                
                bar = parse_aggregate_message(msg, instrument_id, bar_type)
                bars.append(bar)
            
            # Sort bars by timestamp to ensure correct order
            bars.sort(key=lambda x: x.ts_event)
            
            # Save to cache
            self._save_to_cache(bars, cache_path)
            
            return bars
            
        except Exception as e:
            print(f"Error loading bars for {symbol}: {e}")
            return []

    def load_trades(
        self,
        instrument_id: InstrumentId,
        start: Union[str, date, datetime],
        end: Union[str, date, datetime],
        limit: Optional[int] = None,
    ) -> List[TradeTick]:
        """
        Load historical trade ticks from Polygon with caching.
        
        Parameters
        ----------
        instrument_id : InstrumentId
            The instrument ID to load trades for.
        start : str, date, or datetime
            The start date for historical data.
        end : str, date, or datetime
            The end date for historical data.
        limit : int, optional
            The maximum number of trades to return.
            
        Returns
        -------
        list[TradeTick]
            The loaded historical trade ticks.
        """
        symbol = str(instrument_id.symbol)
        
        # Convert dates to string format
        if isinstance(start, (date, datetime)):
            start_str = start.strftime("%Y-%m-%d")
        else:
            start_str = start
            
        if isinstance(end, (date, datetime)):
            end_str = end.strftime("%Y-%m-%d")
        else:
            end_str = end

        # Generate cache key
        cache_key = self._get_cache_key(
            symbol=symbol,
            start=start_str,
            end=end_str,
            data_type="trades",
            limit=limit or 50000,
        )
        cache_path = self._get_cache_path(cache_key)

        # Try cache first
        if self._is_cache_valid(cache_path):
            return self._load_from_cache(cache_path)

        try:
            # Get historical trades from Polygon
            trades = list(self._client.list_trades(
                ticker=symbol,
                timestamp_gte=start_str,
                timestamp_lte=end_str,
                limit=limit or 50000,
            ))
            
            # Convert to NautilusTrader trade ticks
            trade_ticks = []
            for trade in trades:
                # Create trade tick from Polygon trade data
                from nautilus_trader.adapters.polygon.common.parsing import parse_trade_message
                
                # Convert trade to message format
                msg = {
                    "p": trade.price,
                    "s": trade.size,
                    "t": trade.timestamp,  # Polygon timestamps in nanoseconds for trades
                    "i": str(trade.id) if hasattr(trade, 'id') else "",
                }
                
                trade_tick = parse_trade_message(msg, instrument_id)
                trade_ticks.append(trade_tick)
            
            # Sort trades by timestamp
            trade_ticks.sort(key=lambda x: x.ts_event)
            
            # Save to cache
            self._save_to_cache(trade_ticks, cache_path)
            
            return trade_ticks
            
        except Exception as e:
            print(f"Error loading trades for {symbol}: {e}")
            return []

    def load_quotes(
        self,
        instrument_id: InstrumentId,
        start: Union[str, date, datetime],
        end: Union[str, date, datetime],
        limit: Optional[int] = None,
    ) -> List:
        """
        Load historical quote ticks from Polygon with caching.
        
        Parameters
        ----------
        instrument_id : InstrumentId
            The instrument ID to load quotes for.
        start : str, date, or datetime
            The start date for historical data.
        end : str, date, or datetime
            The end date for historical data.
        limit : int, optional
            The maximum number of quotes to return.
            
        Returns
        -------
        list[QuoteTick]
            The loaded historical quote ticks.
        """
        symbol = str(instrument_id.symbol)
        
        # Convert dates to string format
        if isinstance(start, (date, datetime)):
            start_str = start.strftime("%Y-%m-%d")
        else:
            start_str = start
            
        if isinstance(end, (date, datetime)):
            end_str = end.strftime("%Y-%m-%d")
        else:
            end_str = end

        # Generate cache key
        cache_key = self._get_cache_key(
            symbol=symbol,
            start=start_str,
            end=end_str,
            data_type="quotes",
            limit=limit or 50000,
        )
        cache_path = self._get_cache_path(cache_key)

        # Try cache first
        if self._is_cache_valid(cache_path):
            return self._load_from_cache(cache_path)

        try:
            # Get historical quotes from Polygon
            quotes = list(self._client.list_quotes(
                ticker=symbol,
                timestamp_gte=start_str,
                timestamp_lte=end_str,
                limit=limit or 50000,
            ))
            
            # Convert to NautilusTrader quote ticks
            quote_ticks = []
            for quote in quotes:
                # Create quote tick from Polygon quote data
                from nautilus_trader.adapters.polygon.common.parsing import parse_quote_message
                
                # Convert quote to message format
                msg = {
                    "bp": quote.bid,
                    "ap": quote.ask,
                    "bs": quote.bid_size,
                    "as": quote.ask_size,
                    "t": quote.timestamp,  # Polygon timestamps
                }
                
                quote_tick = parse_quote_message(msg, instrument_id)
                quote_ticks.append(quote_tick)
            
            # Sort quotes by timestamp
            quote_ticks.sort(key=lambda x: x.ts_event)
            
            # Save to cache
            self._save_to_cache(quote_ticks, cache_path)
            
            return quote_ticks
            
        except Exception as e:
            print(f"Error loading quotes for {symbol}: {e}")
            return []

    def clear_cache(self) -> None:
        """Clear all cached data."""
        if self._cache_dir.exists():
            for cache_file in self._cache_dir.glob("*.pkl"):
                cache_file.unlink()
    
    def get_cache_info(self) -> dict:
        """
        Get information about cached data.
        
        Returns
        -------
        dict
            Dictionary with cache statistics including file count and total size.
        """
        if not self._cache_dir.exists():
            return {"file_count": 0, "total_size_mb": 0, "expired_files": 0}
        
        cache_files = list(self._cache_dir.glob("*.pkl"))
        total_size = sum(f.stat().st_size for f in cache_files if f.exists())
        
        # Count expired files
        expired_count = 0
        for cache_file in cache_files:
            if not self._is_cache_valid(cache_file):
                expired_count += 1
        
        return {
            "file_count": len(cache_files),
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "expired_files": expired_count,
            "cache_dir": str(self._cache_dir),
        }

    def load_bars_from_csv(
        self,
        file_path: str,
        instrument_id: InstrumentId,
        bar_type: BarType,
    ) -> List[Bar]:
        """
        Load bars from a CSV file.
        
        Expected CSV format:
        timestamp,open,high,low,close,volume
        
        Parameters
        ----------
        file_path : str
            Path to the CSV file.
        instrument_id : InstrumentId
            The instrument ID for the bars.
        bar_type : BarType
            The bar type specification.
            
        Returns
        -------
        list[Bar]
            The loaded bars.
        """
        try:
            df = pd.read_csv(file_path)
            
            # Ensure required columns exist
            required_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
            if not all(col in df.columns for col in required_cols):
                raise ValueError(f"CSV must contain columns: {required_cols}")
            
            bars = []
            for _, row in df.iterrows():
                # Convert timestamp to nanoseconds
                if isinstance(row['timestamp'], str):
                    ts = pd.to_datetime(row['timestamp']).timestamp() * 1_000_000_000  # nanoseconds
                else:
                    ts = int(row['timestamp'] * 1_000_000)  # assume milliseconds
                
                # Create message format
                msg = {
                    "o": row['open'],
                    "h": row['high'],
                    "l": row['low'],
                    "c": row['close'],
                    "v": row['volume'],
                    "e": ts // 1_000_000,  # Convert to milliseconds for parser
                }
                
                bar = parse_aggregate_message(msg, instrument_id, bar_type)
                bars.append(bar)
            
            # Sort bars by timestamp
            bars.sort(key=lambda x: x.ts_event)
            
            return bars
            
        except Exception as e:
            print(f"Error loading bars from CSV {file_path}: {e}")
            return []