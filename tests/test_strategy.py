import numpy as np
import pandas as pd

from src.strategy import generate_signal


def _make_uptrend_df(n=400):
    rng = np.random.default_rng(42)
    prices = 100 + np.cumsum(rng.normal(0.3, 0.5, n))
    high = prices + rng.uniform(0.1, 0.5, n)
    low = prices - rng.uniform(0.1, 0.5, n)
    volume = rng.uniform(80, 120, n)
    open_time = pd.date_range("2026-01-01", periods=n, freq="15min")
    return pd.DataFrame({
        "open_time": open_time, "open": prices, "high": high, "low": low,
        "close": prices, "volume": volume,
    })


def test_generate_signal_returns_none_with_insufficient_data():
    df = _make_uptrend_df(5)
    signal = generate_signal(df, 9, 21, 14, 45, 65, 14, 1.5, 3.0)
    assert signal is None


def test_generate_signal_long_has_valid_sl_tp_ordering():
    df = _make_uptrend_df(400)
    signal = generate_signal(df, 9, 21, 14, 30, 70, 14, 1.5, 3.0, score_threshold=0)
    if signal is not None and signal.side == "LONG":
        assert signal.stop_loss < signal.entry_price < signal.take_profit


def test_generate_signal_score_never_exceeds_100():
    df = _make_uptrend_df(400)
    signal = generate_signal(df, 9, 21, 14, 30, 70, 14, 1.5, 3.0, score_threshold=0)
    if signal is not None:
        assert 0 <= signal.score <= 100


def test_generate_signal_respects_score_threshold():
    df = _make_uptrend_df(400)
    signal = generate_signal(df, 9, 21, 14, 30, 70, 14, 1.5, 3.0, score_threshold=1000)
    assert signal is None
