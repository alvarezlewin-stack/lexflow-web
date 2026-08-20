"""Estrategia con confluencia de factores reales, cada uno calculado (no inventado)
a partir de las velas históricas/en vivo:

  1. Disparador base: cruce de EMAs + RSI en el timeframe operado (obligatorio).
  2. Tendencia de temporalidad superior (1h y 4h, derivadas por remuestreo).
  3. Confluencia con un nivel de retroceso de Fibonacci reciente.
  4. Momentum (histograma MACD alineado con la dirección).
  5. Volumen relativo por encima de la media reciente.

Cada factor de confirmación (2-5) suma puntos a un SCORE de 0 a 100. El disparador
base es obligatorio pero no puntúa por sí solo — si no se alcanza SCORE_THRESHOLD
con las confirmaciones reales, la señal se descarta (NO TRADE). No hay ningún
número de "probabilidad" inventado: el SCORE es una cuenta transparente de
condiciones cumplidas, no una estimación estadística calibrada.

Salida: stop-loss y take-profit fijados en el momento de la entrada, basados en ATR.
"""

from dataclasses import dataclass
from typing import Literal, Optional

import pandas as pd

from .indicators import add_indicators, macd_histogram
from .market_structure import (
    atr_percent,
    fibonacci_retracements,
    near_fibonacci_confluence,
    relative_volume,
    resample_ohlc,
    swing_high_low,
    trend_direction,
    volatility_ratio,
)

Side = Literal["LONG", "SHORT"]

SCORE_PER_FACTOR = 25  # 4 factores de confirmación opcionales, 25 pts c/u


@dataclass(frozen=True)
class Signal:
    side: Side
    entry_price: float
    stop_loss: float
    take_profit: float
    atr_value: float
    score: int
    reasons: tuple[str, ...]


def _crossed_up(prev_fast, prev_slow, fast, slow) -> bool:
    return prev_fast <= prev_slow and fast > slow


def _crossed_down(prev_fast, prev_slow, fast, slow) -> bool:
    return prev_fast >= prev_slow and fast < slow


def _score_confirmations(
    side: Side,
    df: pd.DataFrame,
    entry_price: float,
    atr_value: float,
    ema_trend_period: int,
    swing_lookback: int,
    fib_tolerance_atr_mult: float,
    volume_lookback: int,
    min_relative_volume: float,
) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    # 1) Tendencia de temporalidades superiores (1h y 4h derivadas por remuestreo)
    htf_aligned = 0
    for rule, label in (("1h", "1h"), ("4h", "4h")):
        htf_df = resample_ohlc(df, rule)
        if len(htf_df) < ema_trend_period + 5:
            continue
        direction = trend_direction(htf_df, ema_trend_period)
        wants = "up" if side == "LONG" else "down"
        if direction == wants:
            htf_aligned += 1
    if htf_aligned > 0:
        score += SCORE_PER_FACTOR
        reasons.append(f"Tendencia HTF alineada ({htf_aligned}/2 temporalidades)")

    # 2) Confluencia con Fibonacci del swing reciente
    swing_high, swing_low = swing_high_low(df.iloc[:-1], swing_lookback)
    if swing_high > swing_low:
        levels = fibonacci_retracements(swing_high, swing_low)
        tolerance = atr_value * fib_tolerance_atr_mult
        if near_fibonacci_confluence(entry_price, levels, tolerance):
            score += SCORE_PER_FACTOR
            reasons.append("Precio en confluencia con nivel Fibonacci")

    # 3) Momentum (histograma MACD alineado con la dirección de la señal)
    hist = macd_histogram(df["close"])
    last_hist = hist.iloc[-1]
    if pd.notna(last_hist):
        if (side == "LONG" and last_hist > 0) or (side == "SHORT" and last_hist < 0):
            score += SCORE_PER_FACTOR
            reasons.append("Momentum MACD alineado")

    # 4) Volumen relativo por encima del mínimo exigido
    rel_vol = relative_volume(df, volume_lookback)
    if rel_vol >= min_relative_volume:
        score += SCORE_PER_FACTOR
        reasons.append(f"Volumen relativo {rel_vol:.2f}x sobre la media")

    return score, reasons


def generate_signal(
    klines: pd.DataFrame,
    ema_fast: int,
    ema_slow: int,
    rsi_period: int,
    rsi_min: float,
    rsi_max: float,
    atr_period: int,
    atr_sl_mult: float,
    atr_tp_mult: float,
    ema_trend_period: int = 50,
    swing_lookback: int = 50,
    fib_tolerance_atr_mult: float = 1.0,
    volume_lookback: int = 20,
    min_relative_volume: float = 1.0,
    score_threshold: int = 50,
) -> Optional[Signal]:
    """klines debe tener columnas: open_time, open, high, low, close, volume,
    e incluir solo velas CERRADAS (la última fila es la última vela cerrada)."""

    min_len = max(ema_slow, rsi_period, atr_period, ema_trend_period, swing_lookback) + 5
    if len(klines) < min_len:
        return None

    df = add_indicators(klines, ema_fast, ema_slow, rsi_period, atr_period)
    prev, last = df.iloc[-2], df.iloc[-1]

    if any(pd.isna([prev["ema_fast"], prev["ema_slow"], last["ema_fast"], last["ema_slow"], last["rsi"], last["atr"]])):
        return None

    entry_price = float(last["close"])
    atr_value = float(last["atr"])
    if atr_value <= 0:
        return None

    side: Optional[Side] = None
    stop_loss = take_profit = 0.0

    if _crossed_up(prev["ema_fast"], prev["ema_slow"], last["ema_fast"], last["ema_slow"]):
        if rsi_min <= last["rsi"] <= rsi_max:
            side = "LONG"
            stop_loss = entry_price - atr_sl_mult * atr_value
            take_profit = entry_price + atr_tp_mult * atr_value

    if side is None and _crossed_down(prev["ema_fast"], prev["ema_slow"], last["ema_fast"], last["ema_slow"]):
        short_min, short_max = 100 - rsi_max, 100 - rsi_min
        if short_min <= last["rsi"] <= short_max:
            side = "SHORT"
            stop_loss = entry_price + atr_sl_mult * atr_value
            take_profit = entry_price - atr_tp_mult * atr_value

    if side is None:
        return None

    score, reasons = _score_confirmations(
        side, klines, entry_price, atr_value,
        ema_trend_period, swing_lookback, fib_tolerance_atr_mult,
        volume_lookback, min_relative_volume,
    )

    if score < score_threshold:
        return None

    return Signal(
        side=side,
        entry_price=entry_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        atr_value=atr_value,
        score=score,
        reasons=tuple(reasons),
    )
