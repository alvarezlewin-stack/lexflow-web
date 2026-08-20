"""Análisis de estructura de mercado con datos reales: Fibonacci, tendencia
multi-temporal (derivada por remuestreo), volatilidad relativa y volumen relativo.

Todo acá se calcula a partir de velas reales — nada de esto inventa números.
Fibonacci son niveles geométricos exactos sobre un rango de precio real (swing
alto/bajo observado); la tendencia "de temporalidad superior" se deriva
remuestreando las mismas velas base (ej. 15m -> 1h -> 4h), la misma técnica que
usaría cualquier plataforma de gráficos al cambiar de timeframe.
"""

import pandas as pd

from .indicators import atr, ema

FIB_LEVELS = (0.236, 0.382, 0.5, 0.618, 0.786)


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Remuestrea velas OHLCV a una temporalidad mayor. `df` debe tener
    columna `open_time` (datetime) y columnas open/high/low/close/volume."""
    indexed = df.set_index("open_time")
    out = indexed.resample(rule, label="left", closed="left").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    })
    return out.dropna().reset_index()


def trend_direction(df: pd.DataFrame, ema_period: int = 50) -> str:
    """'up' si el cierre está por encima de la EMA y la EMA tiene pendiente
    positiva; 'down' en el caso simétrico; 'flat' si no hay alineación clara."""
    if len(df) < ema_period + 5:
        return "flat"

    ema_series = ema(df["close"], ema_period)
    last_close = df["close"].iloc[-1]
    last_ema = ema_series.iloc[-1]
    ema_slope = ema_series.iloc[-1] - ema_series.iloc[-5]

    if last_close > last_ema and ema_slope > 0:
        return "up"
    if last_close < last_ema and ema_slope < 0:
        return "down"
    return "flat"


def swing_high_low(df: pd.DataFrame, lookback: int) -> tuple[float, float]:
    """Máximo y mínimo real de las últimas `lookback` velas cerradas (excluye
    la última fila, que se asume ya incluida por el llamador si corresponde)."""
    window = df.iloc[-lookback:]
    return float(window["high"].max()), float(window["low"].min())


def fibonacci_retracements(swing_high: float, swing_low: float) -> dict:
    """Niveles de retroceso entre swing_low y swing_high. Fórmula estándar:
    precio = swing_low + nivel * (swing_high - swing_low)."""
    rng = swing_high - swing_low
    return {level: swing_low + level * rng for level in FIB_LEVELS}


def near_fibonacci_confluence(price: float, levels: dict, tolerance: float) -> bool:
    """True si `price` está a menos de `tolerance` (en precio, ej. ATR * mult)
    de alguno de los niveles de Fibonacci calculados."""
    return any(abs(price - level_price) <= tolerance for level_price in levels.values())


def atr_percent(df: pd.DataFrame, period: int) -> float:
    """ATR como % del precio actual: ATR / Precio * 100."""
    atr_series = atr(df, period)
    last_atr = atr_series.iloc[-1]
    last_close = df["close"].iloc[-1]
    if pd.isna(last_atr) or last_close <= 0:
        return 0.0
    return float(last_atr / last_close * 100)


def volatility_ratio(df: pd.DataFrame, period: int, lookback: int = 50) -> float:
    """Volatilidad actual (ATR) / volatilidad media reciente. >1 = más volátil
    que lo usual; <1 = mercado más tranquilo que lo usual."""
    atr_series = atr(df, period)
    recent = atr_series.iloc[-lookback:]
    mean_atr = recent.mean()
    last_atr = atr_series.iloc[-1]
    if pd.isna(mean_atr) or mean_atr <= 0 or pd.isna(last_atr):
        return 1.0
    return float(last_atr / mean_atr)


def relative_volume(df: pd.DataFrame, lookback: int = 20) -> float:
    """Volumen de la última vela / volumen medio de las `lookback` anteriores."""
    if len(df) < lookback + 1:
        return 1.0
    recent_avg = df["volume"].iloc[-lookback - 1:-1].mean()
    last_volume = df["volume"].iloc[-1]
    if recent_avg <= 0:
        return 1.0
    return float(last_volume / recent_avg)
