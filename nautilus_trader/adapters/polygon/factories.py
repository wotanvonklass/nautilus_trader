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
Polygon factory classes.
"""

import asyncio
from typing import Optional

from polygon import RESTClient

from nautilus_trader.adapters.polygon.common.credentials import PolygonCredentials
from nautilus_trader.adapters.polygon.config import PolygonDataClientConfig
from nautilus_trader.adapters.polygon.data import PolygonLiveDataClient
from nautilus_trader.adapters.polygon.providers import PolygonInstrumentProvider
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock
from nautilus_trader.common.component import MessageBus
from nautilus_trader.live.factories import LiveDataClientFactory
from nautilus_trader.live.data_client import LiveDataClient


class PolygonLiveDataClientFactory(LiveDataClientFactory):
    """
    Provides a factory for Polygon live data clients.
    """

    @staticmethod
    def create(
        loop: asyncio.AbstractEventLoop,
        name: str,
        config: PolygonDataClientConfig,
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
    ) -> LiveDataClient:
        """
        Create a Polygon live data client.

        Parameters
        ----------
        loop : asyncio.AbstractEventLoop
            The event loop for the client.
        name : str
            The client name.
        config : PolygonDataClientConfig
            The configuration for the client.
        msgbus : MessageBus
            The message bus for the client.
        cache : Cache
            The cache for the client.
        clock : LiveClock
            The clock for the client.

        Returns
        -------
        LiveDataClient
            The created client.
        """
        # Create credentials
        if config.api_key:
            credentials = PolygonCredentials(api_key=config.api_key)
        else:
            credentials = PolygonCredentials.from_env()

        # Create REST client for instrument provider
        rest_client = RESTClient(api_key=credentials.api_key)

        # Create instrument provider
        from nautilus_trader.common.component import Logger
        logger = Logger("PolygonInstrumentProvider")
        
        instrument_provider = PolygonInstrumentProvider(
            client=rest_client,
            config=config.instrument_provider,
            logger=logger,
            markets=config.markets,
        )

        # Create and return the data client
        return PolygonLiveDataClient(
            loop=loop,
            client=None,  # Not used
            msgbus=msgbus,
            cache=cache,
            clock=clock,
            instrument_provider=instrument_provider,
            config=config,
        )