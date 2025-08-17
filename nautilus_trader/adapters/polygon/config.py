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
Polygon configuration classes.
"""

from typing import Optional

from nautilus_trader.adapters.polygon.common.enums import PolygonMarket
from nautilus_trader.config import LiveDataClientConfig


class PolygonDataClientConfig(LiveDataClientConfig):
    """
    Configuration for `PolygonLiveDataClient`.
    
    Parameters
    ----------
    api_key : str, optional
        The Polygon API key. If ``None`` then will source the 
        `POLYGON_API_KEY` environment variable.
    markets : list[PolygonMarket], optional  
        The markets to enable. If ``None`` then will default to stocks only.
    use_websocket : bool, default True
        Whether to use WebSocket for real-time data.
    max_retries : int, default 3
        The maximum number of retry attempts for API requests.
    """
    
    api_key: Optional[str] = None
    markets: Optional[list[PolygonMarket]] = None
    use_websocket: bool = True
    max_retries: int = 3
    
    def __post_init__(self) -> None:
        # Set default markets if not provided
        if self.markets is None:
            object.__setattr__(self, "markets", [PolygonMarket.STOCKS])