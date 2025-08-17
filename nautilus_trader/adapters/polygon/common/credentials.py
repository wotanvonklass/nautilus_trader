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

import os
from typing import Optional

from nautilus_trader.core.correctness import PyCondition


class PolygonCredentials:
    """
    Represents Polygon.io API credentials.
    
    Parameters
    ----------
    api_key : str
        The Polygon API key.
        
    Raises
    ------
    ValueError
        If `api_key` is not provided or empty.
    """
    
    def __init__(self, api_key: str) -> None:
        PyCondition.not_none(api_key, "api_key")
        PyCondition.not_empty(api_key, "api_key")
        
        self.api_key = api_key
    
    @classmethod
    def from_env(cls, api_key_env: str = "POLYGON_API_KEY") -> "PolygonCredentials":
        """
        Create credentials from environment variables.
        
        Parameters
        ----------
        api_key_env : str, default "POLYGON_API_KEY"
            The environment variable name for the API key.
            
        Returns
        -------
        PolygonCredentials
        
        Raises
        ------
        RuntimeError
            If the API key environment variable is not set.
        """
        api_key = os.getenv(api_key_env)
        if not api_key:
            raise RuntimeError(f"Environment variable '{api_key_env}' not set")
        
        return cls(api_key=api_key)
    
    def __repr__(self) -> str:
        return f"PolygonCredentials(api_key='***')"