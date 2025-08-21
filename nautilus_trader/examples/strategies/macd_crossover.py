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

from decimal import Decimal

from nautilus_trader.common.enums import LogColor
from nautilus_trader.config import PositiveInt
from nautilus_trader.config import StrategyConfig
from nautilus_trader.core.correctness import PyCondition
from nautilus_trader.core.data import Data
from nautilus_trader.core.message import Event
from nautilus_trader.indicators.custom.macd_crossover import CustomMACDCrossover
from nautilus_trader.model.book import OrderBook
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarType
from nautilus_trader.model.data import OrderBookDeltas
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.data import TradeTick
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.instruments import Instrument
from nautilus_trader.model.objects import Quantity
from nautilus_trader.model.orders import MarketOrder
from nautilus_trader.trading.strategy import Strategy


# *** THIS IS A TEST STRATEGY WITH NO ALPHA ADVANTAGE WHATSOEVER. ***
# *** IT IS NOT INTENDED TO BE USED TO TRADE LIVE WITH REAL MONEY. ***


class MACDCrossoverConfig(StrategyConfig, frozen=True):
    """
    Configuration for ``MACDCrossover`` instances.

    Parameters
    ----------
    instrument_id : InstrumentId
        The instrument ID for the strategy.
    bar_type : BarType
        The bar type for the strategy.
    trade_size : Decimal
        The position size per trade.
    fast_ema_period : int, default 12
        The fast EMA period for MACD.
    slow_ema_period : int, default 26
        The slow EMA period for MACD.
    signal_period : int, default 9
        The signal line EMA period for MACD.
    subscribe_quote_ticks : bool, default False
        If quotes should be subscribed to.
    subscribe_trade_ticks : bool, default True
        If trades should be subscribed to.
    request_bars : bool, default True
        If historical bars should be requested on strategy start.
    unsubscribe_data_on_stop : bool, default True
        If live data feeds should be unsubscribed on strategy stop.
    order_quantity_precision : int, optional
        The quantity precision for strategy market orders.
    order_time_in_force : TimeInForce, optional
        The time in force for strategy market orders.
    close_positions_on_stop : bool, default True
        If all open positions should be closed on strategy stop.
    reduce_only_on_stop : bool, default True
        If position closing market orders on stop should be reduce-only.

    """

    instrument_id: InstrumentId
    bar_type: BarType
    trade_size: Decimal
    fast_ema_period: PositiveInt = 12
    slow_ema_period: PositiveInt = 26
    signal_period: PositiveInt = 9
    subscribe_quote_ticks: bool = False
    subscribe_trade_ticks: bool = True
    request_bars: bool = True
    unsubscribe_data_on_stop: bool = True
    order_quantity_precision: int | None = None
    order_time_in_force: TimeInForce | None = None
    close_positions_on_stop: bool = True
    reduce_only_on_stop: bool = True


class MACDCrossover(Strategy):
    """
    A MACD histogram crossover strategy.

    When the MACD histogram crosses above zero (bullish crossover), enters a long position.
    When the MACD histogram crosses below zero (bearish crossover), enters a short position.

    This strategy uses 5-second bars for high-frequency MACD signals and is designed
    to work with Polygon data feed for enhanced data quality.

    Parameters
    ----------
    config : MACDCrossoverConfig
        The configuration for the instance.

    Raises
    ------
    ValueError
        If `config.fast_ema_period` is not less than `config.slow_ema_period`.

    """

    def __init__(self, config: MACDCrossoverConfig) -> None:
        PyCondition.is_true(
            config.fast_ema_period < config.slow_ema_period,
            f"{config.fast_ema_period=} must be less than {config.slow_ema_period=}",
        )
        super().__init__(config)

        self.instrument: Instrument = None

        # Create the custom MACD crossover indicator for the strategy
        self.macd = CustomMACDCrossover(
            config.fast_ema_period,
            config.slow_ema_period,
            config.signal_period,
        )

    def on_start(self) -> None:
        """
        Actions to be performed on strategy start.
        """
        self.instrument = self.cache.instrument(self.config.instrument_id)
        if self.instrument is None:
            self.log.error(f"Could not find instrument for {self.config.instrument_id}")
            self.stop()
            return

        # Subscribe to bars for manual indicator updating (custom indicators don't auto-register)
        # We'll update the custom MACD manually in on_bar()

        # Get historical data
        if self.config.request_bars:
            from datetime import datetime, timedelta
            self.request_bars(
                self.config.bar_type,
                start=self._clock.utc_now() - timedelta(days=1),
            )

        # Subscribe to real-time data
        self.subscribe_bars(self.config.bar_type)

        if self.config.subscribe_quote_ticks:
            self.subscribe_quote_ticks(self.config.instrument_id)
        if self.config.subscribe_trade_ticks:
            self.subscribe_trade_ticks(self.config.instrument_id)

        self.log.info(
            f"MACD Crossover Strategy started - "
            f"MACD({self.config.fast_ema_period}, {self.config.slow_ema_period}, {self.config.signal_period}) "
            f"on {self.config.bar_type}",
            LogColor.GREEN,
        )

    def on_instrument(self, instrument: Instrument) -> None:
        """
        Actions to be performed when the strategy is running and receives an instrument.

        Parameters
        ----------
        instrument : Instrument
            The instrument received.

        """
        pass

    def on_order_book_deltas(self, deltas: OrderBookDeltas) -> None:
        """
        Actions to be performed when the strategy is running and receives order book
        deltas.

        Parameters
        ----------
        deltas : OrderBookDeltas
            The order book deltas received.

        """
        pass

    def on_order_book(self, order_book: OrderBook) -> None:
        """
        Actions to be performed when the strategy is running and receives an order book.

        Parameters
        ----------
        order_book : OrderBook
            The order book received.

        """
        pass

    def on_quote_tick(self, tick: QuoteTick) -> None:
        """
        Actions to be performed when the strategy is running and receives a quote tick.

        Parameters
        ----------
        tick : QuoteTick
            The tick received.

        """
        # For debugging (must add a subscription)
        if self.config.subscribe_quote_ticks:
            self.log.info(repr(tick), LogColor.CYAN)

    def on_trade_tick(self, tick: TradeTick) -> None:
        """
        Actions to be performed when the strategy is running and receives a trade tick.

        Parameters
        ----------
        tick : TradeTick
            The tick received.

        """
        # For debugging (must add a subscription)
        if self.config.subscribe_trade_ticks:
            self.log.info(repr(tick), LogColor.CYAN)

    def on_bar(self, bar: Bar) -> None:
        """
        Actions to be performed when the strategy is running and receives a bar.

        This is where the main MACD crossover logic is implemented.

        Parameters
        ----------
        bar : Bar
            The bar received.

        """
        # Calculate bar latency (time from bar creation to strategy processing)
        bar_event_time_ns = bar.ts_event  # When bar data occurred
        bar_init_time_ns = bar.ts_init    # When bar object was created
        current_time_ns = self._clock.timestamp_ns()
        
        # Latency analysis
        processing_latency_ms = (current_time_ns - bar_init_time_ns) / 1_000_000
        data_age_ms = (current_time_ns - bar_event_time_ns) / 1_000_000
        
        self.log.info(
            f"📊 Bar received: {bar.close} | "
            f"Event→Init: {(bar_init_time_ns - bar_event_time_ns) / 1_000_000:.1f}ms | "
            f"Processing latency: {processing_latency_ms:.1f}ms | "
            f"Total age: {data_age_ms:.1f}ms",
            LogColor.CYAN
        )

        # Update the custom MACD indicator with new bar data
        self.macd.handle_bar(bar)
        
        # Check if MACD is ready
        if not self.macd.initialized:
            self.log.info(
                f"Waiting for MACD to warm up [Count: {self.macd.count}]",
                color=LogColor.BLUE,
            )
            return  # Wait for MACD to warm up...

        if bar.is_single_price():
            self._log.warning("Bar OHLC is single price; implies no market information")
            return

        # Log MACD state for debugging
        self.log.info(
            f"MACD Line: {self.macd.macd_line:.6f}, Signal: {self.macd.signal_line:.6f}, "
            f"Histogram: {self.macd.histogram:.6f}",
            LogColor.YELLOW,
        )

        # Check for crossovers using built-in detection
        # BULLISH CROSSOVER: Histogram crosses above zero
        if self.macd.is_bullish_crossover():
            self.log.info("🚀 BULLISH CROSSOVER - Histogram crossed above zero", LogColor.GREEN)
            if self.portfolio.is_flat(self.config.instrument_id):
                self.buy("MACD Bullish Crossover")
            elif self.portfolio.is_net_short(self.config.instrument_id):
                self.close_all_positions(self.config.instrument_id)
                self.buy("MACD Bullish Crossover (Cover & Long)")

        # BEARISH CROSSOVER: Histogram crosses below zero
        elif self.macd.is_bearish_crossover():
            self.log.info("🔻 BEARISH CROSSOVER - Histogram crossed below zero", LogColor.RED)
            if self.portfolio.is_flat(self.config.instrument_id):
                self.sell("MACD Bearish Crossover")
            elif self.portfolio.is_net_long(self.config.instrument_id):
                self.close_all_positions(self.config.instrument_id)
                self.sell("MACD Bearish Crossover (Close & Short)")

    def buy(self, reason: str) -> None:
        """
        Execute a buy order with the given reason.
        
        Parameters
        ----------
        reason : str
            The reason for the buy order.
        """
        order: MarketOrder = self.order_factory.market(
            instrument_id=self.config.instrument_id,
            order_side=OrderSide.BUY,
            quantity=self.create_order_qty(),
            time_in_force=self.config.order_time_in_force or TimeInForce.GTC,
        )

        self.submit_order(order)
        self.log.info(f"💰 BUY ORDER SUBMITTED: {reason} | Qty: {order.quantity}", LogColor.GREEN)

    def sell(self, reason: str) -> None:
        """
        Execute a sell order with the given reason.
        
        Parameters
        ----------
        reason : str
            The reason for the sell order.
        """
        order: MarketOrder = self.order_factory.market(
            instrument_id=self.config.instrument_id,
            order_side=OrderSide.SELL,
            quantity=self.create_order_qty(),
            time_in_force=self.config.order_time_in_force or TimeInForce.GTC,
        )

        self.submit_order(order)
        self.log.info(f"💸 SELL ORDER SUBMITTED: {reason} | Qty: {order.quantity}", LogColor.RED)

    def create_order_qty(self) -> Quantity:
        if self.config.order_quantity_precision is not None:
            return Quantity(self.config.trade_size, self.config.order_quantity_precision)
        else:
            return self.instrument.make_qty(self.config.trade_size)

    def on_data(self, data: Data) -> None:
        """
        Actions to be performed when the strategy is running and receives data.

        Parameters
        ----------
        data : Data
            The data received.

        """
        pass

    def on_event(self, event: Event) -> None:
        """
        Actions to be performed when the strategy is running and receives an event.

        Parameters
        ----------
        event : Event
            The event received.

        """
        pass

    def on_stop(self) -> None:
        """
        Actions to be performed when the strategy is stopped.
        """
        self.cancel_all_orders(self.config.instrument_id)
        if self.config.close_positions_on_stop:
            self.close_all_positions(
                instrument_id=self.config.instrument_id,
                reduce_only=self.config.reduce_only_on_stop,
            )

        if self.config.unsubscribe_data_on_stop:
            self.unsubscribe_bars(self.config.bar_type)

        if self.config.unsubscribe_data_on_stop and self.config.subscribe_quote_ticks:
            self.unsubscribe_quote_ticks(self.config.instrument_id)

        if self.config.unsubscribe_data_on_stop and self.config.subscribe_trade_ticks:
            self.unsubscribe_trade_ticks(self.config.instrument_id)

        self.log.info("📊 MACD Crossover Strategy stopped", LogColor.MAGENTA)

    def on_reset(self) -> None:
        """
        Actions to be performed when the strategy is reset.
        """
        # Reset indicators here
        self.macd.reset()

    def on_save(self) -> dict[str, bytes]:
        """
        Actions to be performed when the strategy is saved.

        Create and return a state dictionary of values to be saved.

        Returns
        -------
        dict[str, bytes]
            The strategy state dictionary.

        """
        return {}

    def on_load(self, state: dict[str, bytes]) -> None:
        """
        Actions to be performed when the strategy is loaded.

        Saved state values will be contained in the give state dictionary.

        Parameters
        ----------
        state : dict[str, bytes]
            The strategy state dictionary.

        """
        pass

    def on_dispose(self) -> None:
        """
        Actions to be performed when the strategy is disposed.

        Cleanup any resources used by the strategy here.

        """
        pass