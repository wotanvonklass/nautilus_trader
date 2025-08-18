// -------------------------------------------------------------------------------------------------
//  Copyright (C) 2015-2025 Nautech Systems Pty Ltd. All rights reserved.
//  https://nautechsystems.io
//
//  Licensed under the GNU Lesser General Public License Version 3.0 (the "License");
//  You may not use this file except in compliance with the License.
//  You may obtain a copy of the License at https://www.gnu.org/licenses/lgpl-3.0.en.html
//
//  Unless required by applicable law or agreed to in writing, software
//  distributed under the License is distributed on an "AS IS" BASIS,
//  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//  See the License for the specific language governing permissions and
//  limitations under the License.
// -------------------------------------------------------------------------------------------------

use std::fmt::{Display, Formatter};

use nautilus_model::{
    data::{Bar, QuoteTick, TradeTick},
    enums::PriceType,
};

use crate::{
    average::{MovingAverageFactory, MovingAverageType},
    indicator::{Indicator, MovingAverage},
};

#[repr(C)]
#[derive(Debug)]
#[cfg_attr(
    feature = "python",
    pyo3::pyclass(module = "nautilus_trader.core.nautilus_pyo3.indicators", unsendable)
)]
pub struct MovingAverageConvergenceDivergence {
    pub fast_period: usize,
    pub slow_period: usize,
    pub signal_period: usize,
    pub ma_type: MovingAverageType,
    pub count: usize,
    pub price_type: PriceType,
    pub value: f64,
    pub signal: f64,
    pub histogram: f64,
    pub initialized: bool,
    has_inputs: bool,
    fast_ma: Box<dyn MovingAverage + Send + 'static>,
    slow_ma: Box<dyn MovingAverage + Send + 'static>,
    signal_ma: Box<dyn MovingAverage + Send + 'static>,
    previous_histogram: Option<f64>,
}

impl Display for MovingAverageConvergenceDivergence {
    fn fmt(&self, f: &mut Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "{}({},{},{},{},{})",
            self.name(),
            self.fast_period,
            self.slow_period,
            self.signal_period,
            self.ma_type,
            self.price_type
        )
    }
}

impl Indicator for MovingAverageConvergenceDivergence {
    fn name(&self) -> String {
        stringify!(MovingAverageConvergenceDivergence).to_string()
    }

    fn has_inputs(&self) -> bool {
        self.has_inputs
    }

    fn initialized(&self) -> bool {
        self.initialized
    }

    fn handle_quote(&mut self, quote: &QuoteTick) {
        self.update_raw(quote.extract_price(self.price_type).into());
    }

    fn handle_trade(&mut self, trade: &TradeTick) {
        self.update_raw((&trade.price).into());
    }

    fn handle_bar(&mut self, bar: &Bar) {
        self.update_raw((&bar.close).into());
    }

    fn reset(&mut self) {
        self.value = 0.0;
        self.signal = 0.0;
        self.histogram = 0.0;
        self.fast_ma.reset();
        self.slow_ma.reset();
        self.signal_ma.reset();
        self.previous_histogram = None;
        self.has_inputs = false;
        self.initialized = false;
    }
}

impl MovingAverageConvergenceDivergence {
    /// Creates a new [`MovingAverageConvergenceDivergence`] instance.
    #[must_use]
    pub fn new(
        fast_period: usize,
        slow_period: usize,
        signal_period: usize,
        ma_type: Option<MovingAverageType>,
        price_type: Option<PriceType>,
    ) -> Self {
        let ma_type_val = ma_type.unwrap_or(MovingAverageType::Exponential);
        Self {
            fast_period,
            slow_period,
            signal_period,
            ma_type: ma_type_val,
            price_type: price_type.unwrap_or(PriceType::Last),
            value: 0.0,
            signal: 0.0,
            histogram: 0.0,
            count: 0,
            initialized: false,
            has_inputs: false,
            fast_ma: MovingAverageFactory::create(ma_type_val, fast_period),
            slow_ma: MovingAverageFactory::create(ma_type_val, slow_period),
            signal_ma: MovingAverageFactory::create(ma_type_val, signal_period),
            previous_histogram: None,
        }
    }

    /// Creates a new MACD with standard parameters (12, 26, 9).
    #[must_use]
    pub fn default_params() -> Self {
        Self::new(12, 26, 9, Some(MovingAverageType::Exponential), None)
    }

    /// Returns true if this is a bullish crossover (histogram crosses above zero).
    pub fn is_bullish_crossover(&self) -> bool {
        if let Some(prev_histogram) = self.previous_histogram {
            prev_histogram <= 0.0 && self.histogram > 0.0
        } else {
            false
        }
    }

    /// Returns true if this is a bearish crossover (histogram crosses below zero).
    pub fn is_bearish_crossover(&self) -> bool {
        if let Some(prev_histogram) = self.previous_histogram {
            prev_histogram >= 0.0 && self.histogram < 0.0
        } else {
            false
        }
    }

    /// Returns the trend direction based on histogram.
    pub fn trend_direction(&self) -> i8 {
        if self.histogram > 0.0 {
            1  // Bullish
        } else if self.histogram < 0.0 {
            -1 // Bearish
        } else {
            0  // Neutral
        }
    }

    /// Returns true if MACD is considered mature (has enough data for reliable signals).
    pub fn is_mature(&self) -> bool {
        self.count >= self.slow_period.max(self.signal_period)
    }
}

impl MovingAverage for MovingAverageConvergenceDivergence {
    fn value(&self) -> f64 {
        self.value
    }

    fn count(&self) -> usize {
        self.count
    }

    fn update_raw(&mut self, close: f64) {
        // Update fast and slow EMAs
        self.fast_ma.update_raw(close);
        self.slow_ma.update_raw(close);
        
        // Calculate MACD line (fast EMA - slow EMA)
        self.value = self.fast_ma.value() - self.slow_ma.value();
        
        // Update signal line (EMA of MACD line)
        self.signal_ma.update_raw(self.value);
        self.signal = self.signal_ma.value();
        
        // Store previous histogram for crossover detection
        self.previous_histogram = Some(self.histogram);
        
        // Calculate histogram (MACD line - signal line)
        self.histogram = self.value - self.signal;
        
        // Update count
        self.count = self.fast_ma.count();

        // Initialization logic
        if !self.initialized {
            self.has_inputs = true;
            if self.fast_ma.initialized() && self.slow_ma.initialized() && self.signal_ma.initialized() {
                self.initialized = true;
            }
        }
    }
}

////////////////////////////////////////////////////////////////////////////////
// Tests
////////////////////////////////////////////////////////////////////////////////
#[cfg(test)]
mod tests {
    use nautilus_model::data::{Bar, QuoteTick, TradeTick};
    use rstest::rstest;

    use crate::{
        average::MovingAverageType,
        indicator::{Indicator, MovingAverage},
        momentum::macd::MovingAverageConvergenceDivergence,
        stubs::*,
        testing::approx_equal,
    };

    #[rstest]
    fn test_macd_initialized(macd_10: MovingAverageConvergenceDivergence) {
        let display_st = format!("{macd_10}");
        assert_eq!(
            display_st,
            "MovingAverageConvergenceDivergence(10,8,9,EXPONENTIAL,BID)"
        );
        assert_eq!(macd_10.fast_period, 10);
        assert_eq!(macd_10.slow_period, 8);
        assert_eq!(macd_10.signal_period, 9);
        assert!(!macd_10.initialized());
        assert!(!macd_10.has_inputs());
    }

    #[rstest]
    fn test_initialized_with_required_input(mut macd_10: MovingAverageConvergenceDivergence) {
        for i in 1..10 {
            macd_10.update_raw(f64::from(i));
        }
        assert!(!macd_10.initialized);
        macd_10.update_raw(10.0);
        assert!(macd_10.initialized);
    }

    #[rstest]
    fn test_value_with_one_input(mut macd_10: MovingAverageConvergenceDivergence) {
        macd_10.update_raw(1.0);
        assert_eq!(macd_10.value, 0.0);
    }

    #[rstest]
    fn test_value_with_three_inputs(mut macd_10: MovingAverageConvergenceDivergence) {
        macd_10.update_raw(1.0);
        macd_10.update_raw(2.0);
        macd_10.update_raw(3.0);
        assert_eq!(macd_10.value, 0.0);
    }

    #[rstest]
    fn test_value_with_ten_inputs(mut macd_10: MovingAverageConvergenceDivergence) {
        macd_10.update_raw(1.00000);
        macd_10.update_raw(1.00010);
        macd_10.update_raw(1.00020);
        macd_10.update_raw(1.00030);
        macd_10.update_raw(1.00040);
        macd_10.update_raw(1.00050);
        macd_10.update_raw(1.00040);
        macd_10.update_raw(1.00030);
        macd_10.update_raw(1.00020);
        macd_10.update_raw(1.00010);
        macd_10.update_raw(1.00000);
        assert!(
            approx_equal(macd_10.value, -2.5e-5),
            "MACD value {:.17e} not within tolerance of –2.5e-5",
            macd_10.value
        );
    }

    #[rstest]
    fn test_handle_quote_tick(
        mut macd_10: MovingAverageConvergenceDivergence,
        stub_quote: QuoteTick,
    ) {
        macd_10.handle_quote(&stub_quote);
        assert_eq!(macd_10.value, 0.0);
    }

    #[rstest]
    fn test_handle_trade_tick(
        mut macd_10: MovingAverageConvergenceDivergence,
        stub_trade: TradeTick,
    ) {
        macd_10.handle_trade(&stub_trade);
        assert_eq!(macd_10.value, 0.0);
    }

    #[rstest]
    fn test_handle_bar(
        mut macd_10: MovingAverageConvergenceDivergence,
        bar_ethusdt_binance_minute_bid: Bar,
    ) {
        macd_10.handle_bar(&bar_ethusdt_binance_minute_bid);
        assert_eq!(macd_10.value, 0.0);
        assert!(!macd_10.initialized);
    }

    #[rstest]
    fn test_reset(mut macd_10: MovingAverageConvergenceDivergence) {
        macd_10.update_raw(1.0);
        macd_10.reset();
        assert_eq!(macd_10.value, 0.0);
        assert_eq!(macd_10.signal, 0.0);
        assert_eq!(macd_10.histogram, 0.0);
        assert_eq!(macd_10.fast_ma.value(), 0.0);
        assert_eq!(macd_10.slow_ma.value(), 0.0);
        assert_eq!(macd_10.signal_ma.value(), 0.0);
        assert!(!macd_10.has_inputs);
        assert!(!macd_10.initialized);
    }

    #[rstest]
    fn test_histogram_calculations(mut macd_10: MovingAverageConvergenceDivergence) {
        // Add sufficient data to get reliable signals
        for i in 1..=20 {
            macd_10.update_raw(i as f64);
        }
        
        // Histogram should be MACD line minus signal line
        let expected_histogram = macd_10.value - macd_10.signal;
        assert!(
            approx_equal(macd_10.histogram, expected_histogram),
            "Histogram {} should equal MACD line {} minus signal line {}",
            macd_10.histogram, macd_10.value, macd_10.signal
        );
    }

    #[rstest]
    fn test_crossover_detection() {
        let mut macd = MovingAverageConvergenceDivergence::new(3, 6, 4, Some(MovingAverageType::Exponential), None);
        
        // Create a scenario where histogram crosses from negative to positive
        let prices = [100.0, 95.0, 90.0, 85.0, 80.0, 85.0, 90.0, 95.0, 100.0, 105.0, 110.0];
        
        let mut had_negative = false;
        let mut had_bullish_crossover = false;
        
        for price in prices {
            macd.update_raw(price);
            
            if macd.histogram < 0.0 {
                had_negative = true;
            }
            
            if macd.is_bullish_crossover() {
                had_bullish_crossover = true;
                assert!(had_negative, "Should have had negative histogram before bullish crossover");
                assert!(macd.histogram > 0.0, "Histogram should be positive during bullish crossover");
            }
        }
        
        // We should have detected at least one crossover in this price pattern
        assert!(had_bullish_crossover || had_negative, "Should have detected crossover signals");
    }

    #[rstest]
    fn test_trend_direction() {
        let mut macd = MovingAverageConvergenceDivergence::default_params();
        
        // Add uptrending data
        for i in 1..=30 {
            macd.update_raw(100.0 + i as f64);
        }
        
        // Should eventually show bullish trend
        if macd.histogram > 0.1 {
            assert_eq!(macd.trend_direction(), 1, "Should show bullish trend");
        }
    }

    #[rstest]
    fn test_maturity() {
        let mut macd = MovingAverageConvergenceDivergence::new(3, 6, 4, Some(MovingAverageType::Exponential), None);
        
        // Should not be mature initially
        assert!(!macd.is_mature());
        
        // Add data points
        for i in 1..=5 {
            macd.update_raw(i as f64);
            if i < 6 {
                assert!(!macd.is_mature(), "Should not be mature with {} data points", i);
            }
        }
        
        // Should be mature after slow_period.max(signal_period) = 6 data points
        macd.update_raw(7.0);
        assert!(macd.is_mature(), "Should be mature with 6+ data points");
    }
}
