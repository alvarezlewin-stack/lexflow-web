"""Estrategia: cruce de EMAs confirmado por RSI, con SL/TP basados en ATR.

Regla de entrada LONG:
  - ema_fast cruza por ENCIMA de ema_slow en la última vela cerrada
  - RSI dentro de [rsi_min, rsi_max] (evita comprar sobrecomprado / vender sobrevendido)

Regla de entrada SHORT:
  - ema_fast cruza por DEBAJO de ema_slow en la última vela cerrada
  - RSI dentro de [100-rsi_max, 100-rsi_min]

Salida: stop-loss y take-profit fijados en el momento de la entrada, basados en ATR.
No hay señal de "cierre manual": el bot deja que el SL/TP en el exchange gestionen la salida.
"""

from dataclasses import dataclass
from typing import Literal, Optional

import pandas as pd

from .indicators import add_indicators

Side = Literal["LONG", "SHORT"]


@dataclass(frozen=True)
class Signal:
    side: Side
    entry_price: float
    stop_loss: float
    take_profit: float
    atr_value: float


def _crossed_up(prev_fast, prev_slow, fast, slow) -> bool:
    return prev_fast <= prev_slow and fast > slow


def _crossed_down(prev_fast, prev_slow, fast, slow) -> bool:
    return prev_fast >= prev_slow and fast < slow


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
) -> Optional[Signal]:
    """klines debe tener columnas: open, high, low, close, volume, e incluir
    solo velas CERRADAS (la última fila es la última vela cerrada, no la vela en curso)."""

    min_len = max(ema_slow, rsi_period, atr_period) + 2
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

    if _crossed_up(prev["ema_fast"], prev["ema_slow"], last["ema_fast"], last["ema_slow"]):
        if rsi_min <= last["rsi"] <= rsi_max:
            return Signal(
                side="LONG",
                entry_price=entry_price,
                stop_loss=entry_price - atr_sl_mult * atr_value,
                take_profit=entry_price + atr_tp_mult * atr_value,
                atr_value=atr_value,
            )

    if _crossed_down(prev["ema_fast"], prev["ema_slow"], last["ema_fast"], last["ema_slow"]):
        short_min, short_max = 100 - rsi_max, 100 - rsi_min
        if short_min <= last["rsi"] <= short_max:
            return Signal(
                side="SHORT",
                entry_price=entry_price,
                stop_loss=entry_price + atr_sl_mult * atr_value,
                take_profit=entry_price - atr_tp_mult * atr_value,
                atr_value=atr_value,
            )

    return None
