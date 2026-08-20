import numpy as np
import pandas as pd

from src.market_structure import (
    fibonacci_retracements,
    near_fibonacci_confluence,
    relative_volume,
    resample_ohlc,
    swing_high_low,
    trend_direction,
    volatility_ratio,
)


def test_fibonacci_retracements_between_swing_bounds():
    levels = fibonacci_retracements(swing_high=200.0, swing_low=100.0)
    assert levels[0.5] == 150.0
    assert levels[0.236] == 123.6
    for price in levels.values():
        assert 100.0 <= price <= 200.0


def test_near_fibonacci_confluence_detects_proximity():
    levels = {0.5: 150.0}
    assert near_fibonacci_confluence(150.5, levels, tolerance=1.0) is True
    assert near_fibonacci_confluence(160.0, levels, tolerance=1.0) is False


def test_swing_high_low_matches_window_extremes():
    df = pd.DataFrame({"high": [10, 12, 15, 11, 9], "low": [8, 9, 11, 8, 7]})
    high, low = swing_high_low(df, lookback=5)
    assert high == 15
    assert low == 7


def test_trend_direction_up_for_rising_series():
    n = 100
    prices = 100 + np.cumsum(np.full(n, 0.5))
    df = pd.DataFrame({"close": prices})
    assert trend_direction(df, ema_period=20) == "up"


def test_trend_direction_flat_with_insufficient_data():
    df = pd.DataFrame({"close": [100.0, 101.0, 102.0]})
    assert trend_direction(df, ema_period=50) == "flat"


def test_relative_volume_above_one_when_last_spikes():
    volumes = [10.0] * 20 + [50.0]
    df = pd.DataFrame({"volume": volumes})
    assert relative_volume(df, lookback=20) > 1.0


def test_resample_ohlc_aggregates_correctly():
    open_time = pd.date_range("2026-01-01", periods=8, freq="15min")
    df = pd.DataFrame({
        "open_time": open_time,
        "open": [1, 2, 3, 4, 5, 6, 7, 8],
        "high": [2, 3, 4, 5, 6, 7, 8, 9],
        "low": [0, 1, 2, 3, 4, 5, 6, 7],
        "close": [1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5],
        "volume": [1, 1, 1, 1, 1, 1, 1, 1],
    })
    out = resample_ohlc(df, "1h")
    assert len(out) == 2
    assert out.iloc[0]["open"] == 1
    assert out.iloc[0]["high"] == 5
    assert out.iloc[0]["low"] == 0
    assert out.iloc[0]["volume"] == 4


def test_volatility_ratio_around_one_for_stable_series():
    df = pd.DataFrame({
        "high": [101.0] * 60, "low": [99.0] * 60, "close": [100.0] * 60,
    })
    ratio = volatility_ratio(df, period=14, lookback=50)
    assert 0.5 <= ratio <= 1.5
