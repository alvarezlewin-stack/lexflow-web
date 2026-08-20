import numpy as np
import pandas as pd

from src.strategy import generate_signal


def _make_uptrend_df(n=100):
    rng = np.random.default_rng(42)
    prices = 100 + np.cumsum(rng.normal(0.3, 0.5, n))
    high = prices + rng.uniform(0.1, 0.5, n)
    low = prices - rng.uniform(0.1, 0.5, n)
    return pd.DataFrame({"open": prices, "high": high, "low": low, "close": prices, "volume": 1.0})


def test_generate_signal_returns_none_with_insufficient_data():
    df = _make_uptrend_df(5)
    signal = generate_signal(df, 9, 21, 14, 45, 65, 14, 1.5, 3.0)
    assert signal is None


def test_generate_signal_long_has_valid_sl_tp_ordering():
    df = _make_uptrend_df(150)
    signal = generate_signal(df, 9, 21, 14, 30, 70, 14, 1.5, 3.0)
    if signal is not None and signal.side == "LONG":
        assert signal.stop_loss < signal.entry_price < signal.take_profit
