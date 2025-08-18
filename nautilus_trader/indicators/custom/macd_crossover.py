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
Custom MACD Crossover Indicator with enhanced histogram functionality.

This indicator extends the standard MACD by adding signal line calculation,
histogram computation, and crossover detection methods specifically designed
for high-frequency trading strategies using 5-second bars.

Migrated and enhanced from the deprecated nautilus-trader-alpaca branch.
"""

from enum import Enum
from typing import Optional

from nautilus_trader.indicators.average.ema import ExponentialMovingAverage
from nautilus_trader.indicators.macd import MovingAverageConvergenceDivergence
from nautilus_trader.model.data import Bar


class TrendDirection(Enum):
    """MACD trend direction based on histogram."""
    BULLISH = 1
    BEARISH = -1
    NEUTRAL = 0


class CustomMACDCrossover:
    """
    Custom MACD indicator with histogram crossover detection.
    
    This indicator wraps the standard MACD and adds:
    - Signal line calculation (EMA of MACD line)
    - Histogram calculation (MACD line - Signal line)  
    - Bullish/bearish crossover detection
    - Trend direction analysis
    - Maturity checks for reliable signals
    
    The indicator is designed for high-frequency strategies and provides
    immediate values without warmup periods.
    
    Parameters
    ----------
    fast_period : int, default 12
        The period for the fast EMA.
    slow_period : int, default 26  
        The period for the slow EMA.
    signal_period : int, default 9
        The period for the signal line EMA.
    
    """
    
    def __init__(
        self,
        fast_period: int = 12,
        slow_period: int = 26, 
        signal_period: int = 9,
    ) -> None:
        if fast_period <= 0:
            raise ValueError("fast_period must be positive")
        if slow_period <= fast_period:
            raise ValueError("slow_period must be greater than fast_period")  
        if signal_period <= 0:
            raise ValueError("signal_period must be positive")
            
        self._fast_period = fast_period
        self._slow_period = slow_period
        self._signal_period = signal_period
        
        # Core MACD indicator (provides MACD line = fast EMA - slow EMA)
        self._macd = MovingAverageConvergenceDivergence(fast_period, slow_period)
        
        # Signal line (EMA of MACD line)
        self._signal_ema = ExponentialMovingAverage(signal_period)
        
        # Histogram tracking for crossover detection
        self._previous_histogram: Optional[float] = None
        
        # Current values
        self._macd_line: float = 0.0
        self._signal_line: float = 0.0
        self._histogram: float = 0.0
        self._count: int = 0
        
    def __repr__(self) -> str:
        return f"CustomMACDCrossover({self._fast_period},{self._slow_period},{self._signal_period})"
    
    @property
    def name(self) -> str:
        """Return the indicator name."""
        return "CustomMACDCrossover"
    
    @property
    def fast_period(self) -> int:
        """Return the fast EMA period."""
        return self._fast_period
    
    @property
    def slow_period(self) -> int:
        """Return the slow EMA period."""
        return self._slow_period
        
    @property
    def signal_period(self) -> int:
        """Return the signal EMA period."""
        return self._signal_period
    
    @property
    def count(self) -> int:
        """Return the number of inputs processed."""
        return self._count
    
    @property
    def has_inputs(self) -> bool:
        """Return True if the indicator has received inputs."""
        return self._count > 0
    
    @property
    def initialized(self) -> bool:
        """Return True if the indicator is initialized."""
        return self._macd.initialized and self._signal_ema.initialized
    
    @property
    def value(self) -> float:
        """Return the MACD line value (fast EMA - slow EMA)."""
        return self._macd_line
    
    @property
    def macd_line(self) -> float:
        """Return the MACD line value (fast EMA - slow EMA)."""
        return self._macd_line
    
    @property
    def signal_line(self) -> float:
        """Return the signal line value (EMA of MACD line)."""
        return self._signal_line
    
    @property
    def histogram(self) -> float:
        """Return the histogram value (MACD line - signal line)."""
        return self._histogram
        
    def is_mature(self) -> bool:
        """
        Return True if the indicator has enough data for reliable signals.
        
        The indicator is considered mature when it has processed at least
        as many bars as the maximum of slow_period and signal_period.
        """
        return self._count >= max(self._slow_period, self._signal_period)
    
    def is_bullish_crossover(self) -> bool:
        """
        Return True if histogram crosses above zero (bullish signal).
        
        This indicates the MACD line has crossed above the signal line,
        suggesting upward momentum.
        """
        if self._previous_histogram is None:
            return False
        return self._previous_histogram <= 0.0 and self._histogram > 0.0
    
    def is_bearish_crossover(self) -> bool:
        """
        Return True if histogram crosses below zero (bearish signal).
        
        This indicates the MACD line has crossed below the signal line,
        suggesting downward momentum.
        """
        if self._previous_histogram is None:
            return False
        return self._previous_histogram >= 0.0 and self._histogram < 0.0
    
    def trend_direction(self) -> TrendDirection:
        """
        Return the current trend direction based on histogram.
        
        Returns
        -------
        TrendDirection
            BULLISH if histogram > 0, BEARISH if < 0, NEUTRAL if == 0
        """
        if self._histogram > 0.0:
            return TrendDirection.BULLISH
        elif self._histogram < 0.0:
            return TrendDirection.BEARISH
        else:
            return TrendDirection.NEUTRAL
    
    def handle_bar(self, bar: Bar) -> None:
        """
        Update the indicator with a new bar.
        
        Parameters
        ----------
        bar : Bar
            The bar to process.
        """
        self.update_raw(bar.close)
    
    def update_raw(self, close: float) -> None:
        """
        Update the indicator with a new close price.
        
        Parameters
        ----------
        close : float
            The close price to process.
        """
        # Update the core MACD indicator
        self._macd.update_raw(close)
        self._macd_line = self._macd.value
        
        # Update the signal line (EMA of MACD line)
        self._signal_ema.update_raw(self._macd_line)
        self._signal_line = self._signal_ema.value
        
        # Store previous histogram for crossover detection
        self._previous_histogram = self._histogram
        
        # Calculate new histogram (MACD line - signal line)
        self._histogram = self._macd_line - self._signal_line
        
        # Update count
        self._count += 1
    
    def reset(self) -> None:
        """Reset the indicator to its initial state."""
        self._macd.reset()
        self._signal_ema.reset()
        self._previous_histogram = None
        self._macd_line = 0.0
        self._signal_line = 0.0  
        self._histogram = 0.0
        self._count = 0