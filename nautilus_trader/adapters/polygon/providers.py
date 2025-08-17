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
Polygon instrument provider implementation.
"""

import asyncio
from typing import Dict, List, Optional

from polygon import RESTClient

from nautilus_trader.adapters.polygon.common.credentials import PolygonCredentials
from nautilus_trader.adapters.polygon.common.enums import PolygonMarket
from nautilus_trader.adapters.polygon.common.parsing import parse_polygon_symbol
from nautilus_trader.common.component import LiveClock
from nautilus_trader.common.component import Logger
from nautilus_trader.common.providers import InstrumentProvider
from nautilus_trader.config import InstrumentProviderConfig
from nautilus_trader.core.correctness import PyCondition
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.enums import AssetClass
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Symbol
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.instruments import Instrument
from nautilus_trader.model.instruments.equity import Equity
from nautilus_trader.model.objects import Money
from nautilus_trader.model.objects import Price
from nautilus_trader.model.objects import Quantity


class PolygonInstrumentProvider(InstrumentProvider):
    """
    Provides instrument discovery and management for Polygon markets.
    
    Parameters
    ----------
    client : RESTClient
        The Polygon REST client.
    logger : Logger
        The logger for the provider.
    markets : list[PolygonMarket], optional
        The markets to load instruments from.
    """

    def __init__(
        self,
        client: RESTClient,
        config: InstrumentProviderConfig,
        logger: Logger = None,
        markets: Optional[List[PolygonMarket]] = None,
    ) -> None:
        super().__init__(config=config)
        self._client = client
        if logger:
            self._log = logger
        self._markets = markets or [PolygonMarket.STOCKS]

    async def load_all_async(self, filters: Optional[Dict] = None) -> None:
        """
        Load all instruments asynchronously.
        
        Parameters
        ----------
        filters : dict, optional
            Additional filters to apply when loading instruments.
        """
        self._log.info("Loading instruments from Polygon...")
        
        try:
            for market in self._markets:
                if market == PolygonMarket.STOCKS:
                    await self._load_stocks()
                elif market == PolygonMarket.FOREX:
                    await self._load_forex()
                elif market == PolygonMarket.CRYPTO:
                    await self._load_crypto()
                # Add other markets as needed
                
            self._log.info(f"✅ Loaded {len(self._instruments)} instruments from Polygon")
            
        except Exception as e:
            self._log.error(f"Failed to load instruments: {e}")
            raise

    async def load_ids_async(
        self,
        instrument_ids: List[InstrumentId],
        filters: Optional[Dict] = None,
    ) -> None:
        """
        Load specific instruments by ID.
        
        Parameters
        ----------
        instrument_ids : list[InstrumentId]
            The instrument IDs to load.
        filters : dict, optional
            Additional filters to apply.
        """
        self._log.info(f"Loading {len(instrument_ids)} specific instruments")
        
        for instrument_id in instrument_ids:
            try:
                await self._load_single_instrument(instrument_id)
            except Exception as e:
                self._log.error(f"Failed to load instrument {instrument_id}: {e}")

    async def load_async(
        self,
        instrument_id: InstrumentId,
        filters: Optional[Dict] = None,
    ) -> None:
        """
        Load a single instrument.
        
        Parameters
        ----------
        instrument_id : InstrumentId
            The instrument ID to load.
        filters : dict, optional
            Additional filters to apply.
        """
        await self._load_single_instrument(instrument_id)

    # -- PRIVATE METHODS --------------------------------------------------------------------------

    async def _load_stocks(self) -> None:
        """Load stock instruments."""
        self._log.info("Loading stock instruments...")
        
        try:
            # Get list of tickers (limited for free tier)
            tickers = self._client.list_tickers(
                market="stocks",
                active=True,
                limit=100,  # Limit for free tier
            )
            
            count = 0
            for ticker_info in tickers:
                try:
                    instrument = self._create_stock_instrument(ticker_info)
                    if instrument:
                        self._instruments[instrument.id] = instrument
                        count += 1
                except Exception as e:
                    self._log.warning(f"Failed to create instrument for {ticker_info.ticker}: {e}")
            
            self._log.info(f"Loaded {count} stock instruments")
            
        except Exception as e:
            self._log.error(f"Failed to load stocks: {e}")

    async def _load_forex(self) -> None:
        """Load forex instruments."""
        # Implement forex loading if needed
        self._log.info("Forex instruments loading not implemented yet")

    async def _load_crypto(self) -> None:
        """Load crypto instruments.""" 
        # Implement crypto loading if needed
        self._log.info("Crypto instruments loading not implemented yet")

    async def _load_single_instrument(self, instrument_id: InstrumentId) -> None:
        """Load a single instrument by ID."""
        if instrument_id in self._instruments:
            return
            
        symbol = str(instrument_id.symbol)
        venue = instrument_id.venue
        
        try:
            # Get ticker details
            ticker_details = self._client.get_ticker_details(symbol)
            
            if venue.value == "POLYGON":
                # Create appropriate instrument based on market
                if hasattr(ticker_details, 'market') and ticker_details.market == "stocks":
                    instrument = self._create_stock_instrument(ticker_details)
                    if instrument:
                        self._instruments[instrument_id] = instrument
                        
        except Exception as e:
            self._log.error(f"Failed to load instrument {instrument_id}: {e}")

    def _create_stock_instrument(self, ticker_info) -> Optional[Equity]:
        """Create a stock instrument from ticker info."""
        try:
            symbol = Symbol(ticker_info.ticker)
            venue = Venue("POLYGON")
            instrument_id = InstrumentId(symbol=symbol, venue=venue)
            
            # Get additional details if available
            name = getattr(ticker_info, 'name', ticker_info.ticker)
            
            return Equity(
                instrument_id=instrument_id,
                raw_symbol=Symbol(ticker_info.ticker),
                currency=USD,  # Assume USD for now
                price_precision=2,  # Standard for stocks
                price_increment=Price.from_str("0.01"),
                lot_size=Quantity.from_int(1),
                ts_event=0,
                ts_init=0,
            )
            
        except Exception as e:
            self._log.error(f"Failed to create stock instrument: {e}")
            return None