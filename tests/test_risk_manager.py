from datetime import date

import pytest

from src.risk_manager import DailyLossGuard, compute_position_size


def test_compute_position_size_respects_risk_amount():
    sizing = compute_position_size(
        balance=1000,
        entry_price=100,
        stop_loss=95,
        risk_per_trade_pct=1.0,
        max_leverage=5,
        qty_step=0.001,
    )
    # riesgo = 1% de 1000 = 10; distancia SL = 5 -> qty teórica = 2
    assert sizing.quantity == pytest.approx(2.0, abs=0.01)
    assert sizing.risk_amount == pytest.approx(10.0)


def test_compute_position_size_caps_leverage():
    sizing = compute_position_size(
        balance=100,
        entry_price=100,
        stop_loss=99,
        risk_per_trade_pct=1.0,
        max_leverage=5,
        qty_step=0.001,
    )
    assert sizing.leverage <= 5


def test_compute_position_size_rejects_zero_sl_distance():
    with pytest.raises(ValueError):
        compute_position_size(
            balance=1000, entry_price=100, stop_loss=100,
            risk_per_trade_pct=1.0, max_leverage=5,
        )


def test_daily_loss_guard_halts_after_limit():
    guard = DailyLossGuard(max_daily_loss_pct=3.0)
    today = date(2026, 1, 1)
    guard.reset_if_new_day(today, current_balance=1000)

    assert guard.check(990) is True   # -1%, sigue operando
    assert guard.check(965) is False  # -3.5%, se frena
    assert guard.halted is True


def test_daily_loss_guard_resets_next_day():
    guard = DailyLossGuard(max_daily_loss_pct=3.0)
    day1 = date(2026, 1, 1)
    guard.reset_if_new_day(day1, current_balance=1000)
    guard.check(900)
    assert guard.halted is True

    day2 = date(2026, 1, 2)
    guard.reset_if_new_day(day2, current_balance=900)
    assert guard.halted is False
