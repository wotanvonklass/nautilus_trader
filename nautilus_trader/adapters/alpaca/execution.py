"""
Alpaca execution client for NautilusTrader.
"""

import asyncio
import os
import re
from typing import Optional, Dict
from decimal import Decimal
import json
import aiohttp
from datetime import datetime, timezone
import uuid

from nautilus_trader.adapters.alpaca.config import AlpacaExecClientConfig
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock, MessageBus
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.execution.messages import (
    SubmitOrder,
    SubmitOrderList,
    ModifyOrder,
    CancelOrder,
    CancelAllOrders,
    BatchCancelOrders,
)
from nautilus_trader.live.execution_client import LiveExecutionClient
from nautilus_trader.model.enums import (
    OrderSide,
    OrderType,
    TimeInForce,
    OrderStatus,
    LiquiditySide,
)
from nautilus_trader.model.events import (
    OrderAccepted,
    OrderRejected,
    OrderSubmitted,
    OrderCanceled,
    OrderExpired,
    OrderFilled,
    OrderPendingCancel,
    OrderPendingUpdate,
    OrderUpdated,
)
from nautilus_trader.model.identifiers import (
    AccountId,
    ClientId,
    ClientOrderId,
    InstrumentId,
    VenueOrderId,
    Venue,
    TradeId,
)
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.orders import Order


class AlpacaExecClient(LiveExecutionClient):
    """
    Provides an execution client for Alpaca Markets.
    
    This client handles:
    - Order submission via REST API
    - Order cancellation and modification
    - Position and account reconciliation
    - Order status updates via WebSocket
    """
    
    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
        config: AlpacaExecClientConfig,
        name: str = None,
    ):
        """Initialize the Alpaca execution client."""
        # Generate account ID based on paper trading mode
        account_type = "PAPER" if config.paper_trading else "LIVE"
        account_id = AccountId(f"ALPACA-{account_type}")
        
        super().__init__(
            loop=loop,
            client_id=ClientId(name or "ALPACA"),
            venue=Venue("ALPACA"),
            oms_type=None,  # Will be set during connection
            account_id=account_id,
            msgbus=msgbus,
            cache=cache,
            clock=clock,
        )
        
        self._config = config
        self._session = None
        self._ws = None
        self._ws_task = None
        
        # Track orders
        self._pending_orders: Dict[ClientOrderId, Order] = {}
        self._venue_order_ids: Dict[VenueOrderId, ClientOrderId] = {}
        
        # Get API credentials
        self._api_key = config.api_key or os.getenv('ALPACA_PAPER_API_KEY') or os.getenv('ALPACA_API_KEY')
        self._secret_key = config.secret_key or os.getenv('ALPACA_PAPER_SECRET_KEY') or os.getenv('ALPACA_SECRET_KEY')
        
        if not self._api_key or not self._secret_key:
            raise ValueError("Alpaca API credentials not configured")
        
        # Set URLs based on paper trading flag
        # Gateway override: if ALPACA_REST_API_URL is set, route REST through gateway
        gateway_url = os.getenv("ALPACA_REST_API_URL")
        if gateway_url:
            self._rest_url = gateway_url.rstrip("/")
            self._log.info(f"Using gateway REST URL: {self._rest_url}")
        elif config.paper_trading:
            self._rest_url = "https://paper-api.alpaca.markets"
        else:
            self._rest_url = "https://api.alpaca.markets"

        if config.paper_trading:
            self._ws_url = "wss://paper-api.alpaca.markets/stream/v2/test"
        else:
            self._ws_url = "wss://api.alpaca.markets/stream/v2/live"

        # If using gateway, skip Alpaca auth headers (gateway handles auth)
        if gateway_url:
            self._headers = {}
        else:
            self._headers = {
                "APCA-API-KEY-ID": self._api_key,
                "APCA-API-SECRET-KEY": self._secret_key,
            }
        
        self._log.info(f"Initialized AlpacaExecClient - Paper: {config.paper_trading}")

    # --- Virtual account extraction for gateway routing ---

    _VA_COID_RE = re.compile(r'^([A-Z0-9]+)-(?:r\d+-)?O-')

    def _extract_virtual_account(self, order=None, client_order_id=None) -> Optional[str]:
        """
        Extract virtual account from order tags or client_order_id.

        Checks order tags first (``va:ACCOUNT`` format), then falls back to
        parsing the client_order_id prefix (e.g. ``MV2A-O-...`` or
        ``MV2A-r3-O-...``).
        """
        # Try order tags first
        if order is not None:
            for tag in (order.tags or []):
                tag_str = str(tag)
                if tag_str.startswith("va:"):
                    return tag_str[3:]

        # Fall back to client_order_id parsing
        coid = str(client_order_id) if client_order_id else ""
        m = self._VA_COID_RE.match(coid)
        return m.group(1) if m else None

    async def _connect(self) -> None:
        """Connect to Alpaca execution services."""
        try:
            self._log.info("Connecting to Alpaca execution services...")
            
            # Create aiohttp session
            self._session = aiohttp.ClientSession(headers=self._headers)
            
            # Get account info to verify connection
            async with self._session.get(f"{self._rest_url}/v2/account") as response:
                if response.status == 200:
                    account_data = await response.json()
                    self._log.info(f"Connected to Alpaca account: {account_data['account_number']}")
                    self._log.info(f"Buying power: ${account_data['buying_power']}")
                else:
                    error = await response.text()
                    raise RuntimeError(f"Failed to connect to Alpaca: {error}")
            
            # Connect to WebSocket for order updates
            import websockets
            self._ws = await websockets.connect(self._ws_url)
            
            # Authenticate WebSocket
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
                # Subscribe to trade updates
                sub_msg = {
                    "action": "subscribe",
                    "trades": True,
                    "quotes": False,
                    "bars": False,
                }
                await self._ws.send(json.dumps(sub_msg))
                
                # Start message handler
                self._ws_task = self._loop.create_task(self._handle_ws_messages())
                self._log.info("Connected to Alpaca WebSocket for order updates")
            else:
                raise RuntimeError(f"WebSocket authentication failed: {auth_result}")
                
        except Exception as e:
            self._log.error(f"Failed to connect to Alpaca: {e}")
            raise
    
    async def _disconnect(self) -> None:
        """Disconnect from Alpaca execution services."""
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
            
            self._log.info("Disconnected from Alpaca execution services")
            
        except Exception as e:
            self._log.error(f"Error disconnecting from Alpaca: {e}")
    
    async def _handle_ws_messages(self) -> None:
        """Handle WebSocket messages for order updates."""
        try:
            while True:
                message = await self._ws.recv()
                data = json.loads(message)
                
                for msg in data:
                    msg_type = msg.get("T")
                    
                    if msg_type == "trade_updates":
                        await self._handle_trade_update(msg)
                    elif msg_type == "error":
                        self._log.error(f"Alpaca WebSocket error: {msg}")
                        
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self._log.error(f"Error handling WebSocket messages: {e}")
    
    async def _handle_trade_update(self, msg: dict) -> None:
        """Process trade update message."""
        event = msg.get("event")
        order_data = msg.get("order", {})
        
        # Get client order ID
        venue_order_id = VenueOrderId(order_data["id"])
        client_order_id = self._venue_order_ids.get(venue_order_id)
        
        if not client_order_id:
            # Try to find by client_order_id field
            if "client_order_id" in order_data:
                client_order_id = ClientOrderId(order_data["client_order_id"])
            else:
                self._log.warning(f"Unknown order update: {venue_order_id}")
                return
        
        # Get the order
        order = self._cache.order(client_order_id)
        if not order:
            order = self._pending_orders.get(client_order_id)
            if not order:
                self._log.warning(f"Order not found: {client_order_id}")
                return
        
        # Process based on event type
        if event == "accepted":
            self._handle_order_accepted(order, venue_order_id)
        elif event == "rejected":
            self._handle_order_rejected(order, order_data.get("reject_reason", "Unknown"))
            self._pending_orders.pop(client_order_id, None)
        elif event == "fill":
            self._handle_order_filled(order, order_data)
            self._pending_orders.pop(client_order_id, None)
        elif event == "partial_fill":
            self._handle_order_partially_filled(order, order_data)
        elif event == "canceled":
            self._handle_order_canceled(order)
            self._pending_orders.pop(client_order_id, None)
        elif event == "expired":
            self._handle_order_expired(order)
            self._pending_orders.pop(client_order_id, None)
    
    def _submit_order(self, command: SubmitOrder) -> None:
        """Submit an order to Alpaca."""
        asyncio.create_task(self._submit_order_async(command))
    
    async def _submit_order_async(self, command: SubmitOrder) -> None:
        """Submit an order to Alpaca asynchronously."""
        order = command.order
        
        try:
            # Store pending order
            self._pending_orders[order.client_order_id] = order
            
            # Build Alpaca order request
            order_data = {
                "symbol": order.instrument_id.symbol.value,
                "qty": str(order.quantity),
                "side": "buy" if order.side == OrderSide.BUY else "sell",
                "type": self._convert_order_type(order.order_type),
                "time_in_force": self._convert_time_in_force(order.time_in_force),
                "client_order_id": str(order.client_order_id),
            }
            
            # Add price for limit orders
            if order.order_type == OrderType.LIMIT:
                order_data["limit_price"] = str(order.price)
            elif order.order_type == OrderType.STOP_LIMIT:
                order_data["limit_price"] = str(order.price)
                order_data["stop_price"] = str(order.trigger_price)
            elif order.order_type == OrderType.STOP_MARKET:
                order_data["stop_price"] = str(order.trigger_price)
            
            # Forward virtual account as HTTP header for gateway routing
            extra_headers = {}
            va = self._extract_virtual_account(order=order, client_order_id=order.client_order_id)
            if va:
                extra_headers["X-Virtual-Account"] = va

            # Submit order
            async with self._session.post(
                f"{self._rest_url}/v2/orders",
                json=order_data,
                headers=extra_headers if extra_headers else None,
            ) as response:
                if response.status in (200, 201):
                    result = await response.json()
                    venue_order_id = VenueOrderId(result["id"])
                    
                    # Map venue order ID to client order ID
                    self._venue_order_ids[venue_order_id] = order.client_order_id
                    
                    # Generate submitted event
                    self.generate_order_submitted(
                        strategy_id=order.strategy_id,
                        instrument_id=order.instrument_id,
                        client_order_id=order.client_order_id,
                        ts_event=self._clock.timestamp_ns(),
                    )
                    
                    # Generate accepted event
                    self.generate_order_accepted(
                        strategy_id=order.strategy_id,
                        instrument_id=order.instrument_id,
                        client_order_id=order.client_order_id,
                        venue_order_id=venue_order_id,
                        ts_event=self._clock.timestamp_ns(),
                    )
                    
                    self._log.info(f"Order submitted: {order.client_order_id} -> {venue_order_id}")
                else:
                    error = await response.text()
                    self._log.error(f"Order submission failed: {error}")
                    
                    # Generate rejected event
                    self.generate_order_rejected(
                        strategy_id=order.strategy_id,
                        instrument_id=order.instrument_id,
                        client_order_id=order.client_order_id,
                        reason=error,
                        ts_event=self._clock.timestamp_ns(),
                    )
                    
        except Exception as e:
            self._log.error(f"Error submitting order: {e}")

            # Generate rejected event
            self.generate_order_rejected(
                strategy_id=order.strategy_id,
                instrument_id=order.instrument_id,
                client_order_id=order.client_order_id,
                reason=str(e),
                ts_event=self._clock.timestamp_ns(),
            )
            # Remove from pending on rejection only — keep for modify lookups
            self._pending_orders.pop(order.client_order_id, None)
    
    def _cancel_order(self, command: CancelOrder) -> None:
        """Cancel an order on Alpaca."""
        asyncio.create_task(self._cancel_order_async(command))
    
    async def _cancel_order_async(self, command: CancelOrder) -> None:
        """Cancel an order on Alpaca asynchronously."""
        try:
            # Get venue order ID
            venue_order_id = None
            for vid, cid in self._venue_order_ids.items():
                if cid == command.client_order_id:
                    venue_order_id = vid
                    break
            
            if not venue_order_id:
                self._log.warning(f"Cannot cancel - venue order ID not found for {command.client_order_id}")
                return
            
            # Forward virtual account header for gateway routing
            extra_headers = {}
            original_order = self._pending_orders.get(command.client_order_id)
            va = self._extract_virtual_account(
                order=original_order, client_order_id=command.client_order_id,
            )
            if va:
                extra_headers["X-Virtual-Account"] = va

            # Send cancel request
            async with self._session.delete(
                f"{self._rest_url}/v2/orders/{venue_order_id}",
                headers=extra_headers if extra_headers else None,
            ) as response:
                if response.status in (200, 204):
                    self._log.info(f"Order cancel request sent: {command.client_order_id}")
                else:
                    error = await response.text()
                    self._log.error(f"Order cancel failed: {error}")
                    
        except Exception as e:
            self._log.error(f"Error canceling order: {e}")
    
    def _modify_order(self, command: ModifyOrder) -> None:
        """Modify an order on Alpaca."""
        # Alpaca supports order replacement
        asyncio.create_task(self._modify_order_async(command))
    
    async def _modify_order_async(self, command: ModifyOrder) -> None:
        """Modify an order on Alpaca asynchronously."""
        try:
            # Get venue order ID
            venue_order_id = None
            for vid, cid in self._venue_order_ids.items():
                if cid == command.client_order_id:
                    venue_order_id = vid
                    break
            
            if not venue_order_id:
                self._log.warning(f"Cannot modify - venue order ID not found for {command.client_order_id}")
                return
            
            # Build modification request
            modify_data = {}
            if command.quantity:
                modify_data["qty"] = str(command.quantity)
            if command.price:
                modify_data["limit_price"] = str(command.price)
            
            # Forward virtual account header for gateway routing
            extra_headers = {}
            original_order = self._pending_orders.get(command.client_order_id)
            va = self._extract_virtual_account(
                order=original_order, client_order_id=command.client_order_id,
            )
            if va:
                extra_headers["X-Virtual-Account"] = va

            # Send modification request
            async with self._session.patch(
                f"{self._rest_url}/v2/orders/{venue_order_id}",
                json=modify_data,
                headers=extra_headers if extra_headers else None,
            ) as response:
                if response.status == 200:
                    self._log.info(f"Order modification sent: {command.client_order_id}")
                else:
                    error = await response.text()
                    self._log.error(f"Order modification failed: {error}")
                    
        except Exception as e:
            self._log.error(f"Error modifying order: {e}")
    
    def _convert_order_type(self, order_type: OrderType) -> str:
        """Convert NautilusTrader order type to Alpaca."""
        if order_type == OrderType.MARKET:
            return "market"
        elif order_type == OrderType.LIMIT:
            return "limit"
        elif order_type == OrderType.STOP_MARKET:
            return "stop"
        elif order_type == OrderType.STOP_LIMIT:
            return "stop_limit"
        else:
            raise ValueError(f"Unsupported order type: {order_type}")
    
    def _convert_time_in_force(self, tif: TimeInForce) -> str:
        """Convert NautilusTrader time in force to Alpaca."""
        if tif == TimeInForce.DAY:
            return "day"
        elif tif == TimeInForce.GTC:
            return "gtc"
        elif tif == TimeInForce.IOC:
            return "ioc"
        elif tif == TimeInForce.FOK:
            return "fok"
        else:
            return "day"  # Default to DAY