"""
Alpaca synchronous data loader for NautilusTrader.
"""

import os
import urllib.parse
import json
import hashlib
from datetime import datetime, timezone
from typing import List, Optional
from pathlib import Path

import requests
from nautilus_trader.model.data import TradeTick
from nautilus_trader.model.enums import AggressorSide
from nautilus_trader.model.identifiers import InstrumentId, TradeId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.core.datetime import dt_to_unix_nanos


class AlpacaSyncDataLoader:
    """
    Synchronous data loader for Alpaca Markets API.
    """
    
    def __init__(self, data_dir: Optional[str] = None, enable_cache: bool = True):
        """Initialize with Alpaca credentials from environment."""
        self.data_dir = data_dir
        self.enable_cache = enable_cache
        
        # Create cache directory if caching is enabled
        if self.enable_cache and self.data_dir:
            self.cache_dir = Path(self.data_dir) / "alpaca_cache"
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        else:
            self.cache_dir = None
            
        self.api_key = os.getenv('ALPACA_API_KEY') or os.getenv('ALPACA_PAPER_API_KEY')
        self.secret_key = os.getenv('ALPACA_SECRET_KEY') or os.getenv('ALPACA_PAPER_SECRET_KEY')
        
        if not self.api_key or not self.secret_key:
            raise ValueError("Alpaca API credentials not found in environment variables")
            
        self.base_url = "https://paper-api.alpaca.markets" if "PAPER" in os.environ.get('ALPACA_PAPER_API_KEY', '') else "https://api.alpaca.markets"
        self.data_url = "https://data.alpaca.markets"
        
        self.headers = {
            'APCA-API-KEY-ID': self.api_key,
            'APCA-API-SECRET-KEY': self.secret_key,
        }
    
    @classmethod
    def from_env(cls, data_dir: str, enable_cache: bool = True) -> "AlpacaSyncDataLoader":
        """Create AlpacaSyncDataLoader from environment variables."""
        return cls(data_dir=data_dir, enable_cache=enable_cache)
    
    def _get_cache_key(self, symbol: str, start: datetime, end: datetime, data_type: str = "trades") -> str:
        """Generate a cache key for the given parameters."""
        # Create a unique key based on symbol, time range, and data type
        key_string = f"{symbol}_{data_type}_{start.isoformat()}_{end.isoformat()}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _get_cache_path(self, cache_key: str) -> Path:
        """Get the file path for a cache key."""
        return self.cache_dir / f"{cache_key}.json"
    
    def _load_from_cache(self, cache_key: str) -> Optional[List]:
        """Load data from cache if it exists."""
        if not self.enable_cache or not self.cache_dir:
            return None
            
        cache_path = self._get_cache_path(cache_key)
        if cache_path.exists():
            try:
                with open(cache_path, 'r') as f:
                    data = json.load(f)
                print(f"📁 Loaded {len(data)} records from cache: {cache_path.name}")
                return data
            except Exception as e:
                print(f"⚠️ Cache read error for {cache_path.name}: {e}")
                # Remove corrupted cache file
                cache_path.unlink(missing_ok=True)
        return None
    
    def _save_to_cache(self, cache_key: str, data: List) -> None:
        """Save data to cache."""
        if not self.enable_cache or not self.cache_dir:
            return
            
        cache_path = self._get_cache_path(cache_key)
        try:
            with open(cache_path, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"💾 Saved {len(data)} records to cache: {cache_path.name}")
        except Exception as e:
            print(f"⚠️ Cache write error for {cache_path.name}: {e}")
    
    def load_trades_raw(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
    ) -> Optional[List]:
        """
        Load raw trades with caching support.
        
        Parameters
        ----------
        symbol : str
            The symbol to load trades for.
        start : datetime
            The start datetime for the data.
        end : datetime
            The end datetime for the data.
            
        Returns
        -------
        Optional[List]
            The raw trades as dictionaries, or None if API error.
        """
        # Try to get cached trades first
        trades_cache_key = self._get_cache_key(symbol, start, end, "trades")
        trades = self._load_from_cache(trades_cache_key)
        
        if trades is None:
            # No cached trades, fetch from API
            trades = self._get_trades_raw(symbol, start, end)
            
            # Cache the trades if we got valid data (not None)
            if trades is not None:
                self._save_to_cache(trades_cache_key, trades)
                if trades:
                    print(f"💾 Cached {len(trades)} trades for {symbol}")
                else:
                    print(f"💾 Cached empty trades result for {symbol}")
        else:
            print(f"📁 Using cached trades for {symbol}: {len(trades)} trades")
        
        return trades
    
    def load_trades(
        self,
        instrument_id: InstrumentId,
        start: datetime,
        end: datetime,
    ) -> List[TradeTick]:
        """
        Load trade ticks synchronously from Alpaca.
        
        Parameters
        ----------
        instrument_id : InstrumentId
            The instrument to load trades for.
        start : datetime
            The start datetime for the data.
        end : datetime
            The end datetime for the data.
            
        Returns
        -------
        List[TradeTick]
            The loaded trade ticks.
        """
        symbol = instrument_id.symbol.value
        
        # Format dates for Alpaca API
        start_str = start.strftime('%Y-%m-%dT%H:%M:%SZ')
        end_str = end.strftime('%Y-%m-%dT%H:%M:%SZ')
        
        # Make API request
        url = f"{self.data_url}/v2/stocks/{symbol}/trades"
        params = {
            'start': start_str,
            'end': end_str,
            'limit': 10000,
            'asof': end_str,
            'feed': 'iex',  # Use IEX feed
        }
        
        response = requests.get(url, headers=self.headers, params=params)
        response.raise_for_status()
        
        data = response.json()
        trades = data.get('trades', [])
        
        # Convert to TradeTick objects
        trade_ticks = []
        for i, trade in enumerate(trades):
            trade_tick = TradeTick(
                instrument_id=instrument_id,
                price=Price.from_str(str(trade['p'])),
                size=Quantity.from_int(int(trade['s'])),
                aggressor_side=AggressorSide.NO_AGGRESSOR,
                trade_id=TradeId(str(i)),  # Use index as trade ID
                ts_event=dt_to_unix_nanos(datetime.fromisoformat(trade['t'].replace('Z', '+00:00'))),
                ts_init=dt_to_unix_nanos(datetime.now(timezone.utc)),
            )
            trade_ticks.append(trade_tick)
            
        return trade_ticks
    
    def load_bars(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
        bar_seconds: int = 5,
        bar_milliseconds: Optional[int] = None,
    ) -> List:
        """
        Load trades and aggregate them into bars with caching.
        
        Parameters
        ----------
        symbol : str
            The symbol to load bars for.
        start : datetime
            The start datetime for the data.
        end : datetime  
            The end datetime for the data.
        bar_seconds : int
            Bar aggregation period in seconds (ignored if bar_milliseconds is provided).
        bar_milliseconds : Optional[int]
            Bar aggregation period in milliseconds (overrides bar_seconds if provided).
            
        Returns
        -------
        List
            The aggregated bars as dictionaries.
        """
        # Determine aggregation period
        if bar_milliseconds is not None:
            # Use milliseconds if provided
            aggregation_ms = bar_milliseconds
            aggregation_str = f"bars_{bar_milliseconds}ms"
            freq_str = f'{bar_milliseconds}ms'
        else:
            # Use seconds (default)
            aggregation_ms = bar_seconds * 1000
            aggregation_str = f"bars_{bar_seconds}s"
            freq_str = f'{bar_seconds}s'
        
        # Try loading bars from cache first
        cache_key = self._get_cache_key(symbol, start, end, aggregation_str)
        cached_bars = self._load_from_cache(cache_key)
        if cached_bars is not None:
            return cached_bars
        import pandas as pd
        from collections import defaultdict
        
        # Use the new method that handles trade caching
        trades = self.load_trades_raw(symbol, start, end)
        
        # Check if API call failed (returns None on error)
        if trades is None:
            # API error occurred - do NOT cache, return empty list
            print(f"⚠️ API error for {symbol} - not caching result")
            return []
        
        # Check if we got valid but empty response
        if not trades:
            # Valid API response with no data - cache the empty result
            print(f"📊 No trades found for {symbol} - caching empty result")
            self._save_to_cache(cache_key, [])
            return []
        
        print(f"📊 Loaded {len(trades)} raw trades for {symbol}")
        
        # Convert to DataFrame for better processing
        df = pd.DataFrame(trades)
        
        # Handle Alpaca timestamp format properly
        # Alpaca timestamps come as UTC with 'Z' suffix, but pandas may not parse timezone correctly
        df['timestamp'] = pd.to_datetime(df['t'], utc=True)
        
        # Ensure all timestamps are properly timezone-aware UTC
        if df['timestamp'].dt.tz is None:
            df['timestamp'] = df['timestamp'].dt.tz_localize('UTC')
        elif str(df['timestamp'].dt.tz) != 'UTC':
            df['timestamp'] = df['timestamp'].dt.tz_convert('UTC')
            
        df['price'] = df['p'].astype(float)
        df['size'] = df['s'].astype(int)
        
        # Sort by timestamp
        df = df.sort_values('timestamp')
        
        print(f"🕐 Trade time range: {df['timestamp'].min()} to {df['timestamp'].max()}")
        
        # Create time buckets - round down to nearest interval (supports both seconds and milliseconds)
        df['bar_time'] = df['timestamp'].dt.floor(freq_str)
        
        # Group by bar_time and aggregate OHLC
        bars_df = df.groupby('bar_time').agg({
            'price': ['first', 'max', 'min', 'last'],  # OHLC
            'size': 'sum',  # Volume
            't': 'count'  # Trade count
        }).round(2)
        
        # Flatten column names
        bars_df.columns = ['open', 'high', 'low', 'close', 'volume', 'count']
        
        # Convert to list format
        result = []
        for timestamp, row in bars_df.iterrows():
            # Ensure timestamp is properly formatted with timezone
            if timestamp.tz is None:
                timestamp = timestamp.tz_localize('UTC')
            
            result.append({
                'timestamp': timestamp.isoformat(),
                'open': round(float(row['open']), 2),
                'high': round(float(row['high']), 2), 
                'low': round(float(row['low']), 2),
                'close': round(float(row['close']), 2),
                'volume': int(row['volume'])
            })
        
        print(f"✅ Created {len(result)} {freq_str} bars from trades")
        
        # Save bars to cache
        self._save_to_cache(cache_key, result)
        
        return result
    
    def _get_trades_raw(self, symbol: str, start: datetime, end: datetime) -> Optional[List]:
        """Get raw trades from Alpaca API with pagination support (no caching).
        
        Returns:
            List of trades if successful (can be empty list for valid response with no data)
            None if there was an API/network error
        """
        # Ensure timestamps are in UTC for Alpaca API
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        else:
            start = start.astimezone(timezone.utc)
            
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        else:
            end = end.astimezone(timezone.utc)
        
        # Format dates for Alpaca API (they expect UTC)
        start_str = start.strftime('%Y-%m-%dT%H:%M:%SZ')
        end_str = end.strftime('%Y-%m-%dT%H:%M:%SZ')
        
        all_trades = []
        next_page_token = None
        page_count = 0
        max_pages = 50  # Safety limit to prevent infinite loops
        api_error_occurred = False
        
        while page_count < max_pages:
            page_count += 1
            
            # Make API request
            url = f"{self.data_url}/v2/stocks/{symbol}/trades"
            params = {
                'start': start_str,
                'end': end_str,
                'limit': 10000,
                # 'feed': 'iex',  # Try without feed restriction to get all available data
            }
            
            # Add pagination token if we have one
            if next_page_token:
                params['page_token'] = next_page_token
            
            try:
                response = requests.get(url, headers=self.headers, params=params)
                response.raise_for_status()
                
                data = response.json()
                trades = data.get('trades', [])
                next_page_token = data.get('next_page_token')
                
                if trades:
                    all_trades.extend(trades)
                    print(f"🔍 Page {page_count}: {len(trades)} trades (total: {len(all_trades)})")
                    if page_count == 1:
                        print(f"🔍 API request: {url}?{urllib.parse.urlencode(params)}")
                        print(f"🔍 First trade: {trades[0]}")
                    if len(trades) < 10000:  # Got fewer than limit, likely last page
                        print(f"🔍 Last page: {len(trades)} < 10000 trades")
                        break
                else:
                    print(f"⚠️ No trades returned on page {page_count}")
                    break
                
                # If no next_page_token, we've got all data
                if not next_page_token:
                    print(f"✅ No more pages - pagination complete")
                    break
                    
            except Exception as e:
                print(f"❌ Error loading trades page {page_count} for {symbol}: {e}")
                api_error_occurred = True
                break
        
        # Return None on API error to indicate failure (should not be cached)
        if api_error_occurred:
            return None
        
        if all_trades:
            print(f"🔍 Final result for {symbol}: {len(all_trades)} trades across {page_count} pages")
            print(f"🔍 First trade: {all_trades[0]}")
            print(f"🔍 Last trade: {all_trades[-1]}")
        else:
            print(f"⚠️ No trades returned for {symbol} from {start_str} to {end_str}")
            # This is a valid response with no data - return empty list
        
        # Return the trades (can be empty list for valid response)
        return all_trades