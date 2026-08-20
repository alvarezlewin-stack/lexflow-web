"""Backtest simple, event-driven, sobre velas históricas de Binance Futures.

Usa el endpoint público de klines (no requiere API key) y simula la misma lógica
de entrada/SL/TP que usa el bot en vivo, una posición a la vez.

Uso:
    python -m src.backtest --symbol BTCUSDT --interval 15m --limit 1000
"""

import argparse
import logging

import pandas as pd
import requests

from .strategy import Signal, generate_signal

logger = logging.getLogger("binance_bot.backtest")

PUBLIC_KLINES_URL = "https://fapi.binance.com/fapi/v1/klines"
KLINE_COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume",
    "close_time", "quote_asset_volume", "trades",
    "taker_buy_base", "taker_buy_quote", "ignore",
]


def fetch_public_klines(symbol: str, interval: str, limit: int) -> pd.DataFrame:
    resp = requests.get(
        PUBLIC_KLINES_URL,
        params={"symbol": symbol, "interval": interval, "limit": min(limit, 1500)},
        timeout=15,
    )
    resp.raise_for_status()
    df = pd.DataFrame(resp.json(), columns=KLINE_COLUMNS)
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = df[col].astype(float)
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
    return df


def run_backtest(
    df: pd.DataFrame,
    ema_fast: int = 9,
    ema_slow: int = 21,
    rsi_period: int = 14,
    rsi_min: float = 45,
    rsi_max: float = 65,
    atr_period: int = 14,
    atr_sl_mult: float = 1.5,
    atr_tp_mult: float = 3.0,
    ema_trend_period: int = 50,
    swing_lookback: int = 50,
    fib_tolerance_atr_mult: float = 1.0,
    volume_lookback: int = 20,
    min_relative_volume: float = 1.0,
    score_threshold: int = 50,
    fee_pct: float = 0.04,
) -> dict:
    trades = []
    open_trade: Signal | None = None
    min_bars = max(ema_slow, rsi_period, atr_period, ema_trend_period, swing_lookback) + 5

    for i in range(min_bars, len(df)):
        window = df.iloc[: i + 1]
        last_row = window.iloc[-1]

        if open_trade is not None:
            hit_sl = (
                last_row["low"] <= open_trade.stop_loss
                if open_trade.side == "LONG"
                else last_row["high"] >= open_trade.stop_loss
            )
            hit_tp = (
                last_row["high"] >= open_trade.take_profit
                if open_trade.side == "LONG"
                else last_row["low"] <= open_trade.take_profit
            )
            if hit_sl or hit_tp:
                exit_price = open_trade.stop_loss if hit_sl else open_trade.take_profit
                pnl_pct = (
                    (exit_price - open_trade.entry_price) / open_trade.entry_price
                    if open_trade.side == "LONG"
                    else (open_trade.entry_price - exit_price) / open_trade.entry_price
                ) * 100 - (2 * fee_pct)
                trades.append({
                    "side": open_trade.side, "result": "TP" if hit_tp else "SL",
                    "pnl_pct": pnl_pct, "score": open_trade.score,
                })
                open_trade = None
            continue

        signal = generate_signal(
            window, ema_fast, ema_slow, rsi_period, rsi_min, rsi_max, atr_period, atr_sl_mult, atr_tp_mult,
            ema_trend_period=ema_trend_period, swing_lookback=swing_lookback,
            fib_tolerance_atr_mult=fib_tolerance_atr_mult, volume_lookback=volume_lookback,
            min_relative_volume=min_relative_volume, score_threshold=score_threshold,
        )
        if signal is not None:
            open_trade = signal

    wins = [t for t in trades if t["pnl_pct"] > 0]
    losses = [t for t in trades if t["pnl_pct"] <= 0]
    total_pnl_pct = sum(t["pnl_pct"] for t in trades)

    gross_win = sum(t["pnl_pct"] for t in wins)
    gross_loss = abs(sum(t["pnl_pct"] for t in losses))
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf") if gross_win > 0 else 0.0
    avg_win = (gross_win / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    win_rate = (len(wins) / len(trades)) if trades else 0.0
    expectancy_pct = (win_rate * avg_win) - ((1 - win_rate) * avg_loss)

    equity = 0.0
    peak = 0.0
    max_drawdown_pct = 0.0
    for t in trades:
        equity += t["pnl_pct"]
        peak = max(peak, equity)
        max_drawdown_pct = max(max_drawdown_pct, peak - equity)

    return {
        "total_trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": win_rate * 100,
        "total_pnl_pct": total_pnl_pct,
        "avg_pnl_pct": (total_pnl_pct / len(trades)) if trades else 0.0,
        "profit_factor": profit_factor,
        "expectancy_pct": expectancy_pct,
        "avg_win_pct": avg_win,
        "avg_loss_pct": avg_loss,
        "max_drawdown_pct": max_drawdown_pct,
        "trades": trades,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest de la estrategia EMA+RSI+ATR")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="15m")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--ema-fast", type=int, default=9)
    parser.add_argument("--ema-slow", type=int, default=21)
    parser.add_argument("--rsi-period", type=int, default=14)
    parser.add_argument("--rsi-min", type=float, default=45)
    parser.add_argument("--rsi-max", type=float, default=65)
    parser.add_argument("--atr-period", type=int, default=14)
    parser.add_argument("--atr-sl-mult", type=float, default=1.5)
    parser.add_argument("--atr-tp-mult", type=float, default=3.0)
    parser.add_argument("--ema-trend-period", type=int, default=50)
    parser.add_argument("--swing-lookback", type=int, default=50)
    parser.add_argument("--fib-tolerance-atr-mult", type=float, default=1.0)
    parser.add_argument("--volume-lookback", type=int, default=20)
    parser.add_argument("--min-relative-volume", type=float, default=1.0)
    parser.add_argument("--score-threshold", type=int, default=50)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    df = fetch_public_klines(args.symbol, args.interval, args.limit)
    result = run_backtest(
        df,
        ema_fast=args.ema_fast,
        ema_slow=args.ema_slow,
        rsi_period=args.rsi_period,
        rsi_min=args.rsi_min,
        rsi_max=args.rsi_max,
        atr_period=args.atr_period,
        atr_sl_mult=args.atr_sl_mult,
        atr_tp_mult=args.atr_tp_mult,
        ema_trend_period=args.ema_trend_period,
        swing_lookback=args.swing_lookback,
        fib_tolerance_atr_mult=args.fib_tolerance_atr_mult,
        volume_lookback=args.volume_lookback,
        min_relative_volume=args.min_relative_volume,
        score_threshold=args.score_threshold,
    )

    print(f"Símbolo: {args.symbol} | Timeframe: {args.interval} | Velas: {len(df)} | "
          f"SL={args.atr_sl_mult}x ATR | TP={args.atr_tp_mult}x ATR | SCORE mínimo={args.score_threshold}")
    print(f"Operaciones totales: {result['total_trades']}")
    print(f"Ganadoras / Perdedoras: {result['wins']} / {result['losses']}")
    print(f"Win rate: {result['win_rate_pct']:.1f}%")
    print(f"Profit factor: {result['profit_factor']:.2f}")
    print(f"Expectancy por operación: {result['expectancy_pct']:.2f}%")
    print(f"Ganancia media: {result['avg_win_pct']:.2f}% | Pérdida media: {result['avg_loss_pct']:.2f}%")
    print(f"Máximo drawdown (equity curve en %): {result['max_drawdown_pct']:.2f}%")
    print(f"PnL acumulado: {result['total_pnl_pct']:.2f}%")
    print(f"PnL promedio por operación: {result['avg_pnl_pct']:.2f}%")
    print(
        "\nNota: esto es una simulación simplificada (sin slippage real, sin liquidaciones "
        "por apalancamiento, sin funding). Resultados pasados no garantizan resultados futuros. "
        "El SCORE es una cuenta transparente de confirmaciones cumplidas, no una probabilidad calibrada."
    )


if __name__ == "__main__":
    main()
