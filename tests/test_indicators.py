import numpy as np
import pandas as pd

from src.indicators import atr, ema, rsi


def test_ema_converges_to_constant_series():
    series = pd.Series([100.0] * 50)
    result = ema(series, 10)
    assert np.isclose(result.iloc[-1], 100.0)


def test_rsi_is_100_when_strictly_increasing():
    series = pd.Series(range(1, 60), dtype=float)
    result = rsi(series, 14)
    assert result.iloc[-1] > 90


def test_rsi_is_0_when_strictly_decreasing():
    series = pd.Series(range(60, 1, -1), dtype=float)
    result = rsi(series, 14)
    assert result.iloc[-1] < 10


def test_atr_is_zero_for_flat_candles():
    df = pd.DataFrame({
        "high": [100.0] * 30,
        "low": [100.0] * 30,
        "close": [100.0] * 30,
    })
    result = atr(df, 14)
    assert np.isclose(result.iloc[-1], 0.0)
