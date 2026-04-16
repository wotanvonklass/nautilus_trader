"""
Alpaca data client for NautilusTrader.
"""

import asyncio
import os
from typing import Optional, Dict, List, Set
from decimal import Decimal
import json
import websockets
import aiohttp
from datetime import datetime, timezone

from nautilus_trader.adapters.alpaca.config import AlpacaDataClientConfig
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock, MessageBus
from nautilus_trader.core.datetime import dt_to_unix_nanos
from nautilus_trader.data.messages import (
    SubscribeBars,
    SubscribeTradeTicks,
    SubscribeQuoteTicks,
    UnsubscribeBars,
    UnsubscribeTradeTicks,
    UnsubscribeQuoteTicks,
)
from nautilus_trader.live.data_client import LiveMarketDataClient
from nautilus_trader.model.data import Bar, TradeTick, QuoteTick, BarSpecification
from nautilus_trader.model.enums import BarAggregation, PriceType, AggressorSide
from nautilus_trader.model.identifiers import ClientId, InstrumentId, TradeId, Venue
from nautilus_trader.model.instruments import Instrument
from nautilus_trader.model.objects import Price, Quantity


class AlpacaDataClient(LiveMarketDataClient):
    """
    Provides a data client for Alpaca Markets.
    
    This client handles:
    - WebSocket streaming for real-time trades and quotes
    - Bar aggregation from trade ticks
    - Dynamic instrument subscriptions
    """
    
    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
        config: AlpacaDataClientConfig,
        name: str = None,
    ):
        """Initialize the Alpaca data client."""
        super().__init__(
            loop=loop,
            client_id=ClientId(name or "ALPACA"),
            venue=Venue("ALPACA"),
            msgbus=msgbus,
            cache=cache,
            clock=clock,
        )
        
        self._config = config
        self._ws = None
        self._ws_task = None
        self._session = None
        self._subscribed_symbols: Set[str] = set()
        self._bar_aggregators: Dict[str, Dict] = {}  # symbol -> {aggregator, bar_spec}
        
        # Get API credentials
        self._api_key = config.api_key or os.getenv('ALPACA_PAPER_API_KEY') or os.getenv('ALPACA_API_KEY')
        self._secret_key = config.secret_key or os.getenv('ALPACA_PAPER_SECRET_KEY') or os.getenv('ALPACA_SECRET_KEY')
        
        if not self._api_key or not self._secret_key:
            raise ValueError("Alpaca API credentials not configured")
        
        # Set URLs based on paper trading flag
        if config.paper_trading:
            self._rest_url = "https://paper-api.alpaca.markets"
            self._ws_url = f"wss://stream.data.alpaca.markets/v2/{config.feed}"
        else:
            self._rest_url = "https://api.alpaca.markets"
            self._ws_url = f"wss://stream.data.alpaca.markets/v2/{config.feed}"
        
        self._log.info(f"Initialized AlpacaDataClient - Paper: {config.paper_trading}, Feed: {config.feed}")
    
    async def _connect(self) -> None:
        """Connect to Alpaca data stream."""
        try:
            self._log.info("Connecting to Alpaca WebSocket...")
            
            # Create aiohttp session for REST API
            self._session = aiohttp.ClientSession()
            
            # Connect to WebSocket
            self._ws = await websockets.connect(self._ws_url)
            
            # Authenticate
            auth_msg = {
                "action": "auth",
                "key": self._api_key,
                "secret": self._secret_key
            }
            await self._ws.send(json.dumps(auth_msg))
            
            # Wait for auth response
            response = await self._ws.recv()
            auth_result = json.loads(response)
            
            if auth_result[0].get("T") == "success":
                self._log.info("Successfully authenticated with Alpaca")
                # Start message handler
                self._ws_task = self._loop.create_task(self._handle_messages())
            else:
                raise RuntimeError(f"Alpaca authentication failed: {auth_result}")
                
        except Exception as e:
            self._log.error(f"Failed to connect to Alpaca: {e}")
            raise
    
    async def _disconnect(self) -> None:
        """Disconnect from Alpaca data stream."""
        try:
            if self._ws_task:
                self._ws_task.cancel()
                try:
                    await self._ws_task
                except asyncio.CancelledError:
                    pass
            
            if self._ws:
                await self._ws.close()
            
            if self._session:
                await self._session.close()
            
            self._log.info("Disconnected from Alpaca")
            
        except Exception as e:
            self._log.error(f"Error disconnecting from Alpaca: {e}")
    
    async def _handle_messages(self) -> None:
        """Handle incoming WebSocket messages."""
        try:
            while True:
                message = await self._ws.recv()
                data = json.loads(message)
                
                for msg in data:
                    msg_type = msg.get("T")
                    
                    if msg_type == "t":  # Trade
                        await self._handle_trade(msg)
                    elif msg_type == "q":  # Quote
                        await self._handle_quote(msg)
                    elif msg_type == "b":  # Bar
                        await self._handle_bar(msg)
                    elif msg_type == "error":
                        self._log.error(f"Alpaca error: {msg}")
                        
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self._log.error(f"Error handling Alpaca messages: {e}")
    
    async def _handle_trade(self, msg: dict) -> None:
        """Process trade message and aggregate into bars."""
        symbol = msg["S"]
        
        # Create TradeTick
        instrument_id = InstrumentId(symbol=symbol, venue=self.venue)

        trade_tick = TradeTick(
            instrument_id=instrument_id,
            price=Price.from_str(str(msg["p"])),
            size=Quantity.from_int(msg["s"]),
            aggressor_side=AggressorSide.UNKNOWN,
            trade_id=TradeId(str(msg.get("i", ""))),
            ts_event=dt_to_unix_nanos(datetime.fromisoformat(msg["t"].replace("Z", "+00:00"))),
            ts_init=self._clock.timestamp_ns(),
        )
        
        # Publish trade tick
        self._handle_data(trade_tick)
        
        # Aggregate into bars if needed
        if symbol in self._bar_aggregators:
            aggregator_info = self._bar_aggregators[symbol]
            aggregator_info["aggregator"].handle_trade(trade_tick)
    
    async def _handle_quote(self, msg: dict) -> None:
        """Process quote message."""
        symbol = msg["S"]
        instrument_id = InstrumentId(symbol=symbol, venue=self.venue)

        quote_tick = QuoteTick(
            instrument_id=instrument_id,
            bid_price=Price.from_str(str(msg["bp"])),
            ask_price=Price.from_str(str(msg["ap"])),
            bid_size=Quantity.from_int(msg["bs"]),
            ask_size=Quantity.from_int(msg["as"]),
            ts_event=dt_to_unix_nanos(datetime.fromisoformat(msg["t"].replace("Z", "+00:00"))),
            ts_init=self._clock.timestamp_ns(),
        )
        
        # Publish quote tick
        self._handle_data(quote_tick)
    
    async def _handle_bar(self, msg: dict) -> None:
        """Process bar message (if subscribed to bars directly)."""
        # For now we aggregate our own bars from trades
        pass
    
    def _subscribe_bars(self, command: SubscribeBars) -> None:
        """Subscribe to bar data."""
        symbol = command.instrument_id.symbol.value
        
        # Create bar aggregator for 5-second bars
        if symbol not in self._bar_aggregators:
            from nautilus_trader.data.aggregation import BarBuilder, TimeBarAggregator
            
            bar_spec = BarSpecification(
                step=5,
                aggregation=BarAggregation.SECOND,
                price_type=PriceType.LAST,
            )
            
            bar_builder = BarBuilder(
                instrument=self._cache.instrument(command.instrument_id),
                bar_spec=bar_spec,
            )
            
            aggregator = TimeBarAggregator(
                instrument=self._cache.instrument(command.instrument_id),
                bar_type=command.bar_type,
                bar_builder=bar_builder,
                clock=self._clock,
                build_with_no_updates=False,
                timestamp_on_close=True,
                interval_type="second",
                interval=5,
            )
            
            # Set handler for aggregated bars
            aggregator.register(self._handle_data)
            
            self._bar_aggregators[symbol] = {
                "aggregator": aggregator,
                "bar_spec": bar_spec,
            }
        
        # Subscribe to trades for bar aggregation
        self._log.info(f"Requesting subscription to trades for {symbol}")
        # Use the loop to ensure the task runs
        if self._loop:
            self._loop.create_task(self._subscribe_symbol(symbol, ["trades"]))
        else:
            self._log.error(f"Cannot subscribe to {symbol}: no event loop available")
    
    def _unsubscribe_bars(self, command: UnsubscribeBars) -> None:
        """Unsubscribe from bar data."""
        symbol = command.instrument_id.symbol.value
        
        # Remove bar aggregator
        if symbol in self._bar_aggregators:
            del self._bar_aggregators[symbol]
        
        # Check if we still need trades for this symbol
        if symbol not in self._bar_aggregators:
            if self._loop:
                self._loop.create_task(self._unsubscribe_symbol(symbol, ["trades"]))
            else:
                self._log.warning(f"Cannot unsubscribe from {symbol}: no event loop available")
    
    def _subscribe_trade_ticks(self, command: SubscribeTradeTicks) -> None:
        """Subscribe to trade tick data."""
        symbol = command.instrument_id.symbol.value
        self._log.info(f"Requesting subscription to trade ticks for {symbol}")
        if self._loop:
            self._loop.create_task(self._subscribe_symbol(symbol, ["trades"]))
        else:
            self._log.error(f"Cannot subscribe to {symbol}: no event loop available")
    
    def _unsubscribe_trade_ticks(self, command: UnsubscribeTradeTicks) -> None:
        """Unsubscribe from trade tick data."""
        symbol = command.instrument_id.symbol.value
        
        # Only unsubscribe if not needed for bars
        if symbol not in self._bar_aggregators:
            if self._loop:
                self._loop.create_task(self._unsubscribe_symbol(symbol, ["trades"]))
            else:
                self._log.warning(f"Cannot unsubscribe from {symbol}: no event loop available")
    
    def _subscribe_quote_ticks(self, command: SubscribeQuoteTicks) -> None:
        """Subscribe to quote tick data."""
        symbol = command.instrument_id.symbol.value
        self._log.info(f"Requesting subscription to quote ticks for {symbol}")
        if self._loop:
            self._loop.create_task(self._subscribe_symbol(symbol, ["quotes"]))
        else:
            self._log.error(f"Cannot subscribe to {symbol}: no event loop available")
    
    def _unsubscribe_quote_ticks(self, command: UnsubscribeQuoteTicks) -> None:
        """Unsubscribe from quote tick data."""
        symbol = command.instrument_id.symbol.value
        if self._loop:
            self._loop.create_task(self._unsubscribe_symbol(symbol, ["quotes"]))
        else:
            self._log.warning(f"Cannot unsubscribe from {symbol}: no event loop available")
    
    async def _subscribe_symbol(self, symbol: str, channels: List[str]) -> None:
        """Subscribe to a symbol on specific channels."""
        self._log.info(f"_subscribe_symbol called for {symbol} with channels: {channels}")
        
        if not self._ws:
            self._log.warning(f"Cannot subscribe to {symbol}: WebSocket not connected (self._ws is None)")
            return
        
        # Build subscription message
        sub_msg = {
            "action": "subscribe",
        }
        
        if "trades" in channels:
            sub_msg["trades"] = [symbol]
        if "quotes" in channels:
            sub_msg["quotes"] = [symbol]
        if "bars" in channels:
            sub_msg["bars"] = [symbol]
        
        msg_str = json.dumps(sub_msg)
        self._log.info(f"Sending subscription message: {msg_str}")
        try:
            await self._ws.send(msg_str)
            self._subscribed_symbols.add(symbol)
            self._log.info(f"Successfully sent subscription for {symbol} on channels: {channels}")
        except Exception as e:
            self._log.error(f"Failed to send subscription for {symbol}: {e}")
    
    async def _unsubscribe_symbol(self, symbol: str, channels: List[str]) -> None:
        """Unsubscribe from a symbol on specific channels."""
        if not self._ws:
            return
        
        # Build unsubscription message
        unsub_msg = {
            "action": "unsubscribe",
        }
        
        if "trades" in channels:
            unsub_msg["trades"] = [symbol]
        if "quotes" in channels:
            unsub_msg["quotes"] = [symbol]
        if "bars" in channels:
            unsub_msg["bars"] = [symbol]
        
        await self._ws.send(json.dumps(unsub_msg))
        
        # Remove from subscribed symbols if fully unsubscribed
        if symbol in self._subscribed_symbols:
            self._subscribed_symbols.remove(symbol)
        
        self._log.info(f"Unsubscribed from {symbol} on channels: {channels}")