"""Loop principal del bot de Futuros de Binance.

Seguridad por diseño:
  - Si DRY_RUN=true (default), el bot NUNCA envía órdenes reales: solo calcula la señal,
    el tamaño de posición, y loguea/notifica lo que HABRÍA hecho.
  - Si TESTNET=true, opera contra la testnet de Binance (dinero ficticio) aunque DRY_RUN=false.
  - El freno diario de pérdidas (DailyLossGuard) detiene nuevas entradas si se supera
    MAX_DAILY_LOSS_PCT, incluso en modo real.
"""

import logging
import time
from datetime import datetime, timezone

from .binance_client import FuturesClient
from .config import Config, load_config
from .notifier import TelegramNotifier
from .risk_manager import DailyLossGuard, compute_position_size
from .strategy import generate_signal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("binance_bot")


class TradingBot:
    def __init__(self, config: Config):
        self.config = config
        self.client = FuturesClient(config.api_key, config.api_secret, config.testnet)
        self.notifier = TelegramNotifier(config.telegram_bot_token, config.telegram_chat_id)
        self.loss_guard = DailyLossGuard(config.max_daily_loss_pct)
        self._telegram_offset: int | None = None

        mode = "DRY-RUN (simulado)" if config.dry_run else "REAL"
        network = "TESTNET" if config.testnet else "MAINNET"
        logger.info("Bot iniciado | modo=%s | red=%s | symbol=%s | timeframe=%s",
                    mode, network, config.symbol, config.timeframe)
        if not config.dry_run and not config.testnet:
            logger.warning(
                "*** OPERANDO CON DINERO REAL en MAINNET. Verificá la estrategia con "
                "backtest.py y TESTNET=true antes de confiar en esto a largo plazo. ***"
            )

    def _has_open_position(self) -> bool:
        if self.config.dry_run:
            return False
        return self.client.get_open_position(self.config.symbol) is not None

    def _check_telegram_commands(self) -> None:
        texts, self._telegram_offset = self.notifier.get_commands(self._telegram_offset)
        for text in texts:
            if text.lower().startswith("/status"):
                self.notifier.send(self._build_status_report())

    def _build_status_report(self) -> str:
        cfg = self.config
        mode = "DRY-RUN (simulado)" if cfg.dry_run else "REAL"
        network = "TESTNET" if cfg.testnet else "MAINNET"

        if cfg.dry_run:
            return (
                f"📊 Estado del bot\n"
                f"Modo: {mode} | Red: {network} | Símbolo: {cfg.symbol}\n"
                f"En DRY_RUN no hay balance ni posiciones reales para reportar."
            )

        balance = self.client.get_available_balance()
        position = self.client.get_open_position(cfg.symbol)
        start_balance = self.loss_guard.start_balance
        daily_pnl = (balance - start_balance) if start_balance else 0.0

        lines = [
            "📊 Estado del bot",
            f"Modo: {mode} | Red: {network} | Símbolo: {cfg.symbol}",
            f"Balance disponible: ${balance:.2f} USDT",
            f"Resultado del día: ${daily_pnl:+.2f} USDT",
            f"Freno diario: {'ACTIVADO ⛔' if self.loss_guard.halted else 'OK ✅'}",
        ]

        if position:
            lines.append(
                f"Posición abierta: {position['positionAmt']} {cfg.symbol} @ "
                f"{position['entryPrice']} | PnL no realizado: ${float(position['unRealizedProfit']):+.2f}"
            )
        else:
            lines.append("Sin posición abierta.")

        return "\n".join(lines)

    def run_once(self) -> None:
        cfg = self.config
        today = datetime.now(timezone.utc).date()

        balance = 0.0 if cfg.dry_run else self.client.get_available_balance()
        self.loss_guard.reset_if_new_day(today, balance)

        if not cfg.dry_run and not self.loss_guard.check(balance):
            logger.warning("Freno diario de pérdidas activado (%.2f%%). No se abren nuevas posiciones hoy.",
                            cfg.max_daily_loss_pct)
            return

        if self._has_open_position():
            logger.info("Ya hay una posición abierta en %s, no se buscan nuevas señales.", cfg.symbol)
            return

        klines = self.client.get_klines(
            cfg.symbol, cfg.timeframe,
            limit=max(400, cfg.ema_trend_period * 8, cfg.swing_lookback * 2),
        )
        signal = generate_signal(
            klines,
            ema_fast=cfg.ema_fast,
            ema_slow=cfg.ema_slow,
            rsi_period=cfg.rsi_period,
            rsi_min=cfg.rsi_min,
            rsi_max=cfg.rsi_max,
            atr_period=cfg.atr_period,
            atr_sl_mult=cfg.atr_sl_mult,
            atr_tp_mult=cfg.atr_tp_mult,
            ema_trend_period=cfg.ema_trend_period,
            swing_lookback=cfg.swing_lookback,
            fib_tolerance_atr_mult=cfg.fib_tolerance_atr_mult,
            volume_lookback=cfg.volume_lookback,
            min_relative_volume=cfg.min_relative_volume,
            score_threshold=cfg.score_threshold,
        )

        if signal is None:
            logger.debug("Sin señal en esta vela.")
            return

        effective_balance = balance if not cfg.dry_run else 1000.0  # balance ficticio solo para loguear tamaño en dry-run
        sizing = compute_position_size(
            balance=effective_balance,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            risk_per_trade_pct=cfg.risk_per_trade_pct,
            max_leverage=cfg.max_leverage,
        )

        reasons_text = "; ".join(signal.reasons) if signal.reasons else "solo disparador base (sin confirmaciones extra)"
        msg = (
            f"Señal {signal.side} en {cfg.symbol} | SCORE={signal.score}/100\n"
            f"entrada={signal.entry_price:.2f} SL={signal.stop_loss:.2f} TP={signal.take_profit:.2f}\n"
            f"qty={sizing.quantity} leverage={sizing.leverage}x riesgo=${sizing.risk_amount:.2f}\n"
            f"Confirmaciones: {reasons_text}"
        )
        logger.info(msg)
        self.notifier.send(msg)

        if cfg.dry_run:
            logger.info("DRY_RUN activo: no se envía ninguna orden real.")
            return

        self._execute(signal, sizing)

    def _execute(self, signal, sizing) -> None:
        cfg = self.config
        symbol = cfg.symbol
        entry_side = "BUY" if signal.side == "LONG" else "SELL"
        exit_side = "SELL" if signal.side == "LONG" else "BUY"

        self.client.set_leverage(symbol, sizing.leverage)
        self.client.place_market_order(symbol, entry_side, sizing.quantity)
        self.client.place_stop_loss(symbol, exit_side, signal.stop_loss, sizing.quantity)
        self.client.place_take_profit(symbol, exit_side, signal.take_profit, sizing.quantity)

        confirm = f"Orden {signal.side} ejecutada en {symbol}, qty={sizing.quantity}, SL/TP colocados."
        logger.info(confirm)
        self.notifier.send(confirm)

    def run_forever(self) -> None:
        while True:
            try:
                self._check_telegram_commands()
                self.run_once()
            except Exception as exc:  # noqa: BLE001 - el bot no debe morir por un error puntual de red/API
                logger.exception("Error en el ciclo del bot: %s", exc)
                self.notifier.send(f"⚠️ Error en el bot: {exc}")
            time.sleep(self.config.poll_interval_seconds)


def main() -> None:
    config = load_config()
    bot = TradingBot(config)
    bot.run_forever()


if __name__ == "__main__":
    main()
