"""Wrapper delgado sobre python-binance para Futures (testnet o real)."""

import logging

import pandas as pd
from binance.client import Client

logger = logging.getLogger("binance_bot.client")

KLINE_COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume",
    "close_time", "quote_asset_volume", "trades",
    "taker_buy_base", "taker_buy_quote", "ignore",
]


class FuturesClient:
    def __init__(self, api_key: str, api_secret: str, testnet: bool):
        self.testnet = testnet
        self.client = Client(api_key, api_secret, testnet=testnet)
        if testnet:
            self.client.FUTURES_URL = "https://testnet.binancefuture.com/fapi"

    def get_klines(self, symbol: str, interval: str, limit: int = 200) -> pd.DataFrame:
        raw = self.client.futures_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(raw, columns=KLINE_COLUMNS)
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = df[col].astype(float)
        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
        # La última vela puede estar en curso: la excluimos para trabajar solo con velas cerradas.
        return df.iloc[:-1].reset_index(drop=True)

    def get_available_balance(self, asset: str = "USDT") -> float:
        balances = self.client.futures_account_balance()
        for b in balances:
            if b["asset"] == asset:
                return float(b["availableBalance"])
        return 0.0

    def get_open_position(self, symbol: str) -> dict | None:
        positions = self.client.futures_position_information(symbol=symbol)
        for p in positions:
            amt = float(p["positionAmt"])
            if amt != 0:
                return p
        return None

    def set_leverage(self, symbol: str, leverage: int) -> None:
        self.client.futures_change_leverage(symbol=symbol, leverage=leverage)

    def place_market_order(self, symbol: str, side: str, quantity: float) -> dict:
        return self.client.futures_create_order(
            symbol=symbol, side=side, type="MARKET", quantity=quantity,
        )

    def place_stop_loss(self, symbol: str, side: str, stop_price: float, quantity: float) -> dict:
        return self.client.futures_create_order(
            symbol=symbol,
            side=side,
            type="STOP_MARKET",
            stopPrice=round(stop_price, 2),
            closePosition=False,
            quantity=quantity,
            reduceOnly=True,
        )

    def place_take_profit(self, symbol: str, side: str, stop_price: float, quantity: float) -> dict:
        return self.client.futures_create_order(
            symbol=symbol,
            side=side,
            type="TAKE_PROFIT_MARKET",
            stopPrice=round(stop_price, 2),
            closePosition=False,
            quantity=quantity,
            reduceOnly=True,
        )

    def cancel_all_open_orders(self, symbol: str) -> None:
        self.client.futures_cancel_all_open_orders(symbol=symbol)
