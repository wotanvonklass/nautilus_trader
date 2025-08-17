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
Polygon adapter for NautilusTrader.

Provides integration with Polygon.io for market data.
"""

from nautilus_trader.adapters.polygon.config import PolygonDataClientConfig
from nautilus_trader.adapters.polygon.data import PolygonLiveDataClient
from nautilus_trader.adapters.polygon.factories import PolygonLiveDataClientFactory
from nautilus_trader.adapters.polygon.loaders import PolygonDataLoader
from nautilus_trader.adapters.polygon.providers import PolygonInstrumentProvider

# Polygon adapter identifier
POLYGON = "POLYGON"

__all__ = [
    "POLYGON",
    "PolygonDataClientConfig", 
    "PolygonLiveDataClient",
    "PolygonLiveDataClientFactory",
    "PolygonDataLoader",
    "PolygonInstrumentProvider",
]