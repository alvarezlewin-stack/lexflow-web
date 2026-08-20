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
    fee_pct: float = 0.04,
) -> dict:
    trades = []
    open_trade: Signal | None = None
    min_bars = max(ema_slow, rsi_period, atr_period) + 2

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
                trades.append({"side": open_trade.side, "result": "TP" if hit_tp else "SL", "pnl_pct": pnl_pct})
                open_trade = None
            continue

        signal = generate_signal(
            window, ema_fast, ema_slow, rsi_period, rsi_min, rsi_max, atr_period, atr_sl_mult, atr_tp_mult
        )
        if signal is not None:
            open_trade = signal

    wins = [t for t in trades if t["pnl_pct"] > 0]
    losses = [t for t in trades if t["pnl_pct"] <= 0]
    total_pnl_pct = sum(t["pnl_pct"] for t in trades)

    return {
        "total_trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": (len(wins) / len(trades) * 100) if trades else 0.0,
        "total_pnl_pct": total_pnl_pct,
        "avg_pnl_pct": (total_pnl_pct / len(trades)) if trades else 0.0,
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
    )

    print(f"Símbolo: {args.symbol} | Timeframe: {args.interval} | Velas: {len(df)} | "
          f"SL={args.atr_sl_mult}x ATR | TP={args.atr_tp_mult}x ATR")
    print(f"Operaciones totales: {result['total_trades']}")
    print(f"Ganadoras / Perdedoras: {result['wins']} / {result['losses']}")
    print(f"Win rate: {result['win_rate_pct']:.1f}%")
    print(f"PnL acumulado: {result['total_pnl_pct']:.2f}%")
    print(f"PnL promedio por operación: {result['avg_pnl_pct']:.2f}%")
    print(
        "\nNota: esto es una simulación simplificada (sin slippage real, sin liquidaciones "
        "por apalancamiento). Resultados pasados no garantizan resultados futuros."
    )


if __name__ == "__main__":
    main()
