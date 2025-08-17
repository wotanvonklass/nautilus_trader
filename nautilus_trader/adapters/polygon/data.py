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
Polygon live data client implementation.
"""

import asyncio
from typing import Any, Dict, List, Optional

from polygon import RESTClient, WebSocketClient
from polygon.websocket.models import WebSocketMessage

from nautilus_trader.adapters.polygon.common.credentials import PolygonCredentials
from nautilus_trader.adapters.polygon.common.enums import PolygonAssetClass
from nautilus_trader.adapters.polygon.common.enums import PolygonWebSocketChannel
from nautilus_trader.adapters.polygon.common.parsing import parse_aggregate_message
from nautilus_trader.adapters.polygon.common.parsing import parse_quote_message
from nautilus_trader.adapters.polygon.common.parsing import parse_trade_message
from nautilus_trader.adapters.polygon.common.parsing import polygon_timespan_to_bar_spec
from nautilus_trader.adapters.polygon.config import PolygonDataClientConfig
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock
from nautilus_trader.common.component import MessageBus
from nautilus_trader.core.correctness import PyCondition
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.data.messages import RequestBars
from nautilus_trader.data.messages import SubscribeBars
from nautilus_trader.data.messages import SubscribeQuoteTicks
from nautilus_trader.data.messages import SubscribeTradeTicks
from nautilus_trader.data.messages import UnsubscribeBars
from nautilus_trader.data.messages import UnsubscribeQuoteTicks
from nautilus_trader.data.messages import UnsubscribeTradeTicks
from nautilus_trader.live.data_client import LiveMarketDataClient
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarType
from nautilus_trader.model.identifiers import ClientId
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Venue


class PolygonLiveDataClient(LiveMarketDataClient):
    """
    Provides a data client for Polygon.io market data.
    
    Parameters
    ----------
    loop : asyncio.AbstractEventLoop
        The event loop for the client.
    client : HttpClient
        The HTTP client.
    msgbus : MessageBus
        The message bus for the client.
    cache : Cache
        The cache for the client.
    clock : LiveClock
        The clock for the client.
    config : PolygonDataClientConfig
        The configuration for the client.
    """

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        client: None,  # Not used, kept for compatibility
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
        instrument_provider,
        config: PolygonDataClientConfig,
    ) -> None:
        # Set up credentials
        if config.api_key:
            self._credentials = PolygonCredentials(api_key=config.api_key)
        else:
            self._credentials = PolygonCredentials.from_env()
        
        # Initialize Polygon clients
        self._rest_client = RESTClient(api_key=self._credentials.api_key)
        self._ws_client: Optional[WebSocketClient] = None
        
        # Configuration
        self._config = config
        self._use_websocket = config.use_websocket
        
        # WebSocket subscriptions tracking
        self._subscriptions: Dict[str, InstrumentId] = {}
        self._topic_bar_type: Dict[str, BarType] = {}  # Map channels to bar types
        self._ws_running = False
        
        super().__init__(
            loop=loop,
            client_id=ClientId("POLYGON"),
            venue=None,  # Multi-venue
            msgbus=msgbus,
            cache=cache,
            clock=clock,
            instrument_provider=instrument_provider,
        )

    async def _connect(self) -> None:
        """Connect to Polygon services."""
        self._log.info("Connecting to Polygon...")
        
        # Initialize instrument provider
        await self._instrument_provider.initialize()
        self._send_all_instruments_to_data_engine()
        
        if self._use_websocket:
            try:
                # Initialize WebSocket client
                self._ws_client = WebSocketClient(
                    api_key=self._credentials.api_key,
                    feed="delayed.polygon.io",  # Use delayed feed for free tier
                )
                
                self._log.info("✅ Connected to Polygon WebSocket")
            except Exception as e:
                self._log.error(f"Failed to connect to Polygon WebSocket: {e}")
                raise
        
        self._log.info("✅ Connected to Polygon REST API")

    async def _disconnect(self) -> None:
        """Disconnect from Polygon services."""
        self._log.info("Disconnecting from Polygon...")
        
        if self._ws_client and self._ws_running:
            try:
                # Stop WebSocket client
                self._ws_running = False
                # Note: The polygon client doesn't have an explicit disconnect method
                self._ws_client = None
                self._log.info("Disconnected from Polygon WebSocket")
            except Exception as e:
                self._log.error(f"Error disconnecting from WebSocket: {e}")
        
        # Clear subscriptions and tracking
        self._subscriptions.clear()
        self._topic_bar_type.clear()
        self._log.info("✅ Disconnected from Polygon")

    # -- SUBSCRIPTIONS ----------------------------------------------------------------------------

    async def _subscribe_trade_ticks(self, command: SubscribeTradeTicks) -> None:
        """Subscribe to trade ticks."""
        if not self._use_websocket:
            self._log.warning("WebSocket disabled - trade tick subscriptions not supported")
            return
            
        instrument_id = command.instrument_id
        symbol = self._extract_symbol(instrument_id)
        
        self._log.info(f"Subscribing to trade ticks for {symbol}")
        
        # Start WebSocket if not running
        if not self._ws_running:
            await self._start_websocket()
        
        # Subscribe to trades channel
        channel = f"T.{symbol}"
        self._subscriptions[channel] = instrument_id
        
        if self._ws_client:
            self._ws_client.subscribe(channel)
            self._log.info(f"✅ Subscribed to trades: {channel}")

    async def _subscribe_quote_ticks(self, command: SubscribeQuoteTicks) -> None:
        """Subscribe to quote ticks."""
        if not self._use_websocket:
            self._log.warning("WebSocket disabled - quote tick subscriptions not supported")
            return
            
        instrument_id = command.instrument_id
        symbol = self._extract_symbol(instrument_id)
        
        self._log.info(f"Subscribing to quote ticks for {symbol}")
        
        # Start WebSocket if not running
        if not self._ws_running:
            await self._start_websocket()
        
        # Subscribe to quotes channel
        channel = f"Q.{symbol}"
        self._subscriptions[channel] = instrument_id
        
        if self._ws_client:
            self._ws_client.subscribe(channel)
            self._log.info(f"✅ Subscribed to quotes: {channel}")

    async def _subscribe_bars(self, command: SubscribeBars) -> None:
        """Subscribe to bars."""
        if not self._use_websocket:
            self._log.warning("WebSocket disabled - bar subscriptions not supported")
            return
            
        instrument_id = command.bar_type.instrument_id
        symbol = self._extract_symbol(instrument_id)
        
        self._log.info(f"Subscribing to bars for {symbol}")
        
        # Start WebSocket if not running
        if not self._ws_running:
            await self._start_websocket()
        
        # For minute bars, use minute aggregates. For everything else, use second aggregates  
        bar_spec = command.bar_type.spec
        if bar_spec.step == 60:  # Exactly 1 minute - use minute aggregates
            channel = f"AM.{symbol}"
        else:  # Use second aggregates for other intervals
            channel = f"A.{symbol}"
            
        # Store the mapping for both A and AM channels for this symbol
        # This handles cases where Polygon might send either type
        both_channels = [f"A.{symbol}", f"AM.{symbol}"]
        for ch in both_channels:
            self._subscriptions[ch] = instrument_id
            self._topic_bar_type[ch] = command.bar_type
        
        if self._ws_client:
            self._ws_client.subscribe(channel)
            self._log.info(f"✅ Subscribed to bars: {channel}")

    async def _unsubscribe_trade_ticks(self, command: UnsubscribeTradeTicks) -> None:
        """Unsubscribe from trade ticks."""
        instrument_id = command.instrument_id
        symbol = self._extract_symbol(instrument_id)
        channel = f"T.{symbol}"
        
        if channel in self._subscriptions:
            del self._subscriptions[channel]
            if self._ws_client:
                self._ws_client.unsubscribe(channel)
            self._log.info(f"Unsubscribed from trades: {channel}")

    async def _unsubscribe_quote_ticks(self, command: UnsubscribeQuoteTicks) -> None:
        """Unsubscribe from quote ticks."""
        instrument_id = command.instrument_id
        symbol = self._extract_symbol(instrument_id)
        channel = f"Q.{symbol}"
        
        if channel in self._subscriptions:
            del self._subscriptions[channel]
            if self._ws_client:
                self._ws_client.unsubscribe(channel)
            self._log.info(f"Unsubscribed from quotes: {channel}")

    async def _unsubscribe_bars(self, command: UnsubscribeBars) -> None:
        """Unsubscribe from bars."""
        instrument_id = command.bar_type.instrument_id
        symbol = self._extract_symbol(instrument_id)
        
        # Determine which channel was originally subscribed to
        bar_spec = command.bar_type.spec
        if bar_spec.step == 60:  # Exactly 1 minute - was using minute aggregates
            primary_channel = f"AM.{symbol}"
        else:  # Was using second aggregates
            primary_channel = f"A.{symbol}"
        
        # Unsubscribe from the primary channel
        if self._ws_client:
            self._ws_client.unsubscribe(primary_channel)
            self._log.info(f"Unsubscribed from bars: {primary_channel}")
        
        # Clean up both possible channels from tracking
        for channel_prefix in ["A", "AM"]:
            channel = f"{channel_prefix}.{symbol}"
            self._subscriptions.pop(channel, None)
            self._topic_bar_type.pop(channel, None)

    # -- REQUESTS ---------------------------------------------------------------------------------

    async def _request_bars(self, request: RequestBars) -> None:
        """Request historical bars."""
        self._log.info(f"Requesting historical bars: {request}")
        
        try:
            instrument_id = request.bar_type.instrument_id
            symbol = self._extract_symbol(instrument_id)
            
            # Convert timestamps
            from_date = request.start.strftime("%Y-%m-%d") if request.start else "2023-01-01"
            to_date = request.end.strftime("%Y-%m-%d") if request.end else "2024-01-01"
            
            # Use 1-minute bars for simplicity
            aggs = list(self._rest_client.list_aggs(
                ticker=symbol,
                multiplier=1,
                timespan="minute",
                from_=from_date,
                to=to_date,
                limit=request.limit if request.limit else 5000,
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
                    "e": agg.timestamp,  # Already in milliseconds
                }
                
                bar = parse_aggregate_message(msg, instrument_id, request.bar_type)
                bars.append(bar)
            
            self._handle_bars(
                request.bar_type,
                bars,
                None,  # partial bars
                request.id,
                request.start,
                request.end,
                request.params,
            )
            self._log.info(f"✅ Received {len(bars)} historical bars for {symbol}")
            
        except Exception as e:
            self._log.error(f"Error requesting bars: {e}")

    # -- PRIVATE METHODS --------------------------------------------------------------------------

    async def _start_websocket(self) -> None:
        """Start the WebSocket client."""
        if self._ws_running or not self._ws_client:
            return
            
        try:
            self._ws_running = True
            
            # Start WebSocket in background task
            asyncio.create_task(self._run_websocket())
            self._log.info("Started Polygon WebSocket client")
            
        except Exception as e:
            self._log.error(f"Failed to start WebSocket: {e}")
            self._ws_running = False

    async def _run_websocket(self) -> None:
        """Run the WebSocket client message loop."""
        if not self._ws_client:
            return
            
        def handle_message(msgs: List[WebSocketMessage]) -> None:
            """Handle incoming WebSocket messages."""
            for msg in msgs:
                try:
                    self._handle_ws_message(msg)
                except Exception as e:
                    self._log.error(f"Error handling WebSocket message: {e}")
        
        try:
            # The Polygon WebSocket client needs to be run in a background thread
            # since it uses blocking operations
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                await self._loop.run_in_executor(
                    executor, 
                    lambda: self._ws_client.run(handle_message)
                )
        except Exception as e:
            self._log.error(f"WebSocket error: {e}")
        finally:
            self._ws_running = False

    def _handle_ws_message(self, msg: WebSocketMessage) -> None:
        """Handle a WebSocket message."""
        # Convert WebSocketMessage to dict for parsing
        msg_dict = msg.__dict__
        
        # Determine message type and route appropriately
        event_type = msg_dict.get("ev", "")
        symbol = msg_dict.get("sym", "")
        
        # Find matching subscription
        channel_candidates = [
            f"T.{symbol}",  # Trades
            f"Q.{symbol}",  # Quotes  
            f"A.{symbol}",  # Second aggregates
            f"AM.{symbol}", # Minute aggregates
        ]
        
        instrument_id = None
        for channel in channel_candidates:
            if channel in self._subscriptions:
                instrument_id = self._subscriptions[channel]
                break
        
        if not instrument_id:
            return  # No matching subscription
        
        try:
            if event_type == "T":  # Trade
                trade_tick = parse_trade_message(msg_dict, instrument_id)
                self._handle_trade_tick(trade_tick)
                
            elif event_type == "Q":  # Quote
                quote_tick = parse_quote_message(msg_dict, instrument_id)
                self._handle_quote_tick(quote_tick)
                
            elif event_type in ["A", "AM"]:  # Aggregates (bars)
                # Find the correct bar type for this channel
                channel = f"{event_type}.{symbol}"
                bar_type = self._topic_bar_type.get(channel)
                
                if bar_type is None:
                    self._log.warning(f"Received bar data for {symbol} but no matching subscription found")
                    return
                    
                bar = parse_aggregate_message(msg_dict, instrument_id, bar_type)
                self._handle_data(bar)
                
        except Exception as e:
            self._log.error(f"Error parsing message: {e}")

    def _send_all_instruments_to_data_engine(self) -> None:
        """Send all loaded instruments to the data engine."""
        for instrument in self._instrument_provider.get_all().values():
            self._handle_data(instrument)
        
        for currency in self._instrument_provider.currencies().values():
            self._cache.add_currency(currency)

    def _extract_symbol(self, instrument_id: InstrumentId) -> str:
        """Extract symbol from instrument ID."""
        return str(instrument_id.symbol)