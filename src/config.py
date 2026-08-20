import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _float(name: str, default: float) -> float:
    val = os.getenv(name)
    return float(val) if val else default


def _int(name: str, default: int) -> int:
    val = os.getenv(name)
    return int(val) if val else default


@dataclass(frozen=True)
class Config:
    api_key: str
    api_secret: str
    testnet: bool
    dry_run: bool

    symbol: str
    timeframe: str
    ema_fast: int
    ema_slow: int
    rsi_period: int
    rsi_min: float
    rsi_max: float
    atr_period: int
    atr_sl_mult: float
    atr_tp_mult: float

    ema_trend_period: int
    swing_lookback: int
    fib_tolerance_atr_mult: float
    volume_lookback: int
    min_relative_volume: float
    score_threshold: int

    risk_per_trade_pct: float
    max_leverage: int
    max_daily_loss_pct: float

    telegram_bot_token: str
    telegram_chat_id: str

    poll_interval_seconds: int

    def validate(self) -> None:
        if not self.dry_run:
            if not self.api_key or not self.api_secret:
                raise ValueError(
                    "Faltan BINANCE_API_KEY / BINANCE_API_SECRET en el .env. "
                    "No se puede operar en real (DRY_RUN=false) sin credenciales."
                )
        if self.risk_per_trade_pct <= 0 or self.risk_per_trade_pct > 10:
            raise ValueError("RISK_PER_TRADE_PCT fuera de rango razonable (0-10%).")
        if self.max_leverage < 1 or self.max_leverage > 20:
            raise ValueError("MAX_LEVERAGE fuera de rango razonable (1-20).")
        if self.ema_fast >= self.ema_slow:
            raise ValueError("EMA_FAST debe ser menor que EMA_SLOW.")


def load_config() -> Config:
    cfg = Config(
        api_key=os.getenv("BINANCE_API_KEY", ""),
        api_secret=os.getenv("BINANCE_API_SECRET", ""),
        testnet=_bool("TESTNET", True),
        dry_run=_bool("DRY_RUN", True),
        symbol=os.getenv("SYMBOL", "BTCUSDT").upper(),
        timeframe=os.getenv("TIMEFRAME", "15m"),
        ema_fast=_int("EMA_FAST", 9),
        ema_slow=_int("EMA_SLOW", 21),
        rsi_period=_int("RSI_PERIOD", 14),
        rsi_min=_float("RSI_MIN", 45),
        rsi_max=_float("RSI_MAX", 65),
        atr_period=_int("ATR_PERIOD", 14),
        atr_sl_mult=_float("ATR_SL_MULT", 1.5),
        atr_tp_mult=_float("ATR_TP_MULT", 3.0),
        ema_trend_period=_int("EMA_TREND_PERIOD", 50),
        swing_lookback=_int("SWING_LOOKBACK", 50),
        fib_tolerance_atr_mult=_float("FIB_TOLERANCE_ATR_MULT", 1.0),
        volume_lookback=_int("VOLUME_LOOKBACK", 20),
        min_relative_volume=_float("MIN_RELATIVE_VOLUME", 1.0),
        score_threshold=_int("SCORE_THRESHOLD", 50),
        risk_per_trade_pct=_float("RISK_PER_TRADE_PCT", 1.0),
        max_leverage=_int("MAX_LEVERAGE", 5),
        max_daily_loss_pct=_float("MAX_DAILY_LOSS_PCT", 3.0),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        poll_interval_seconds=_int("POLL_INTERVAL_SECONDS", 30),
    )
    cfg.validate()
    return cfg
