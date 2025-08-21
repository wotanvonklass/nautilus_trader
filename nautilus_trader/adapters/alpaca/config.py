"""
Alpaca configuration for NautilusTrader.
"""

from typing import Optional

from nautilus_trader.config import LiveDataClientConfig, LiveExecClientConfig


class AlpacaDataClientConfig(LiveDataClientConfig, frozen=True):
    """
    Configuration for Alpaca data client.
    
    Parameters
    ----------
    api_key : str, optional
        The Alpaca API key. If None, will use ALPACA_PAPER_API_KEY or ALPACA_API_KEY env var.
    secret_key : str, optional
        The Alpaca secret key. If None, will use ALPACA_PAPER_SECRET_KEY or ALPACA_SECRET_KEY env var.
    paper_trading : bool, default True
        Whether to use paper trading mode (SAFETY: defaults to True).
    feed : str, default "iex"
        The data feed to use ("iex" for free, "sip" for premium).
    use_regular_trading_hours : bool, default True
        Whether to only receive data during regular trading hours (9:30 AM - 4:00 PM ET).
    rate_limit_per_minute : int, default 200
        The rate limit per minute for API requests.
    """
    
    api_key: Optional[str] = None
    secret_key: Optional[str] = None
    paper_trading: bool = True  # SAFETY: Default to paper trading
    feed: str = "iex"  # Free IEX feed (vs "sip" premium)
    use_regular_trading_hours: bool = True
    rate_limit_per_minute: int = 200


class AlpacaExecClientConfig(LiveExecClientConfig, frozen=True):
    """
    Configuration for Alpaca execution client.
    
    Parameters
    ----------
    api_key : str, optional
        The Alpaca API key. If None, will use ALPACA_PAPER_API_KEY or ALPACA_API_KEY env var.
    secret_key : str, optional
        The Alpaca secret key. If None, will use ALPACA_PAPER_SECRET_KEY or ALPACA_SECRET_KEY env var.
    paper_trading : bool, default True
        Whether to use paper trading mode (SAFETY: defaults to True).
    validate_orders : bool, default True
        Whether to validate orders before submission.
    max_retry_attempts : int, default 3
        Maximum number of retry attempts for failed operations.
    """
    
    api_key: Optional[str] = None
    secret_key: Optional[str] = None
    paper_trading: bool = True  # SAFETY: Default to paper trading
    validate_orders: bool = True
    max_retry_attempts: int = 3