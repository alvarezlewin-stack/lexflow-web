"""Gestión de riesgo: tamaño de posición, tope de apalancamiento y freno diario de pérdidas.

El objetivo de este módulo es que ningún bug de estrategia pueda hacer perder más de lo
que el usuario definió como tolerable, ni por operación ni por día.
"""

from dataclasses import dataclass
from datetime import date


@dataclass
class PositionSize:
    quantity: float
    leverage: int
    notional: float
    risk_amount: float


def compute_position_size(
    balance: float,
    entry_price: float,
    stop_loss: float,
    risk_per_trade_pct: float,
    max_leverage: int,
    qty_step: float = 0.001,
) -> PositionSize:
    """Calcula la cantidad a operar para que, si el precio toca el stop-loss,
    la pérdida sea aproximadamente risk_per_trade_pct% del balance."""

    if balance <= 0:
        raise ValueError("Balance debe ser positivo.")

    risk_amount = balance * (risk_per_trade_pct / 100)
    sl_distance = abs(entry_price - stop_loss)
    if sl_distance <= 0:
        raise ValueError("Distancia de stop-loss inválida.")

    raw_qty = risk_amount / sl_distance
    quantity = _round_step(raw_qty, qty_step)

    notional = quantity * entry_price
    required_leverage = max(1, min(max_leverage, _ceil_leverage(notional, balance)))

    return PositionSize(
        quantity=quantity,
        leverage=required_leverage,
        notional=notional,
        risk_amount=risk_amount,
    )


def _round_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    return round(value // step * step, 8)


def _ceil_leverage(notional: float, balance: float) -> int:
    if balance <= 0:
        return 1
    import math

    return max(1, math.ceil(notional / balance))


class DailyLossGuard:
    """Corta el trading si la pérdida acumulada del día supera el límite configurado."""

    def __init__(self, max_daily_loss_pct: float):
        self.max_daily_loss_pct = max_daily_loss_pct
        self._day: date | None = None
        self._start_balance: float | None = None
        self._halted = False

    def reset_if_new_day(self, today: date, current_balance: float) -> None:
        if self._day != today:
            self._day = today
            self._start_balance = current_balance
            self._halted = False

    def check(self, current_balance: float) -> bool:
        """Devuelve True si se puede seguir operando, False si el freno se activó."""
        if self._start_balance is None or self._start_balance <= 0:
            return True
        loss_pct = (self._start_balance - current_balance) / self._start_balance * 100
        if loss_pct >= self.max_daily_loss_pct:
            self._halted = True
        return not self._halted

    @property
    def halted(self) -> bool:
        return self._halted

    @property
    def start_balance(self) -> float | None:
        return self._start_balance
