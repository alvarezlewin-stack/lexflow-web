# Bot de Trading — Binance Futures

Bot de trading algorítmico para Binance Futures en Python. Estrategia por defecto:
**cruce de EMAs (9/21) confirmado por RSI**, con **stop-loss y take-profit basados en ATR**.
Incluye gestión de riesgo por operación, freno diario de pérdidas, backtesting y
notificaciones opcionales por Telegram.

> ⚠️ **Ninguna estrategia garantiza ganancias.** Este bot te da reglas claras, gestión de
> riesgo y una forma de medir el rendimiento histórico (backtest) antes de arriesgar dinero
> real. Los futuros con apalancamiento pueden liquidar tu cuenta si no gestionás el riesgo.
> Usalo bajo tu propia responsabilidad.

## Capas de seguridad

El bot tiene dos interruptores independientes:

| Variable | Efecto |
|---|---|
| `TESTNET=true/false` | `true` = opera contra la testnet de Binance (dinero ficticio). `false` = mainnet real. |
| `DRY_RUN=true/false` | `true` = **nunca** manda órdenes, solo calcula y loguea la señal. `false` = ejecuta órdenes de verdad (reales si además `TESTNET=false`). |

Por defecto (`.env.example`) el bot arranca en `TESTNET=true` + `DRY_RUN=true`: no toca tu
cuenta ni siquiera en testnet. Vas subiendo de nivel a propósito:

1. `TESTNET=true, DRY_RUN=true` → ver qué señales generaría, sin ejecutar nada.
2. `TESTNET=true, DRY_RUN=false` → ejecuta órdenes reales pero en la testnet (dinero ficticio).
3. `TESTNET=false, DRY_RUN=false` → dinero real. Recién acá arriesgás capital de verdad.

Además hay un **freno diario de pérdidas** (`MAX_DAILY_LOSS_PCT`): si en un día se pierde más
de ese porcentaje del balance, el bot deja de abrir posiciones nuevas hasta el día siguiente.

## 1. Crear las API keys en Binance (paso a paso)

1. Entrá a [binance.com](https://www.binance.com) → ícono de perfil → **API Management**.
2. Creá una nueva API key (te va a pedir 2FA).
3. **Restringí los permisos al mínimo necesario**:
   - ✅ Habilitar **Futures** (Enable Futures).
   - ✅ Habilitar **Reading** (lectura de balance/posiciones).
   - ❌ **NO** habilites "Enable Withdrawals" (retiros). El bot nunca necesita retirar fondos;
     si alguien roba la key sin este permiso, no puede sacar tu dinero, solo operar.
4. **Restringí por IP** ("Restrict access to trusted IPs only") y agregá la IP del servidor
   donde vas a correr el bot. Si corrés en tu PC con IP dinámica, vas a tener que
   actualizarla cuando cambie, pero es mucho más seguro que dejarlo abierto.
5. Copiá `API Key` y `Secret Key` — el secret solo se muestra una vez.
6. Para probar primero sin arriesgar nada real: creá también unas keys en la
   [Binance Futures Testnet](https://testnet.binancefuture.com/) (login separado con GitHub,
   te da saldo ficticio de USDT). Usá esas keys mientras `TESTNET=true`.
7. Pegá las keys en tu `.env` (nunca las subas a git — `.env` ya está en `.gitignore`).

## 2. Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# editá .env con tus API keys y preferencias
```

## 3. Backtest (recomendado antes que nada)

No requiere API keys, usa el endpoint público de klines:

```bash
python -m src.backtest --symbol BTCUSDT --interval 15m --limit 1000
```

Ajustá `EMA_FAST`, `EMA_SLOW`, `RSI_MIN/MAX`, `ATR_SL_MULT`, `ATR_TP_MULT` en `.env` (o los
parámetros por defecto en `src/backtest.py`) y volvé a correr para comparar resultados.

## 4. Correr el bot

```bash
python -m src.bot
```

El bot corre en loop, revisa la última vela cerrada cada `POLL_INTERVAL_SECONDS`, y solo abre
posición si no hay una ya abierta en el símbolo configurado. El stop-loss y take-profit se
colocan en el exchange (`STOP_MARKET` / `TAKE_PROFIT_MARKET`, `reduceOnly`) en el momento de
la entrada, así que aunque el bot se caiga la posición sigue protegida.

## 5. Notificaciones por Telegram (opcional)

1. Hablale a [@BotFather](https://t.me/BotFather) en Telegram, creá un bot, copiá el token.
2. Mandale un mensaje a tu bot y consultá `https://api.telegram.org/bot<TOKEN>/getUpdates`
   para obtener tu `chat_id`.
3. Completá `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en `.env`.

## Estructura del proyecto

```
src/
  config.py         # carga y valida variables de entorno
  indicators.py      # EMA, RSI, ATR
  strategy.py         # lógica de señales (entrada + SL/TP)
  risk_manager.py     # tamaño de posición, freno diario de pérdidas
  binance_client.py   # wrapper sobre python-binance (Futures)
  notifier.py          # notificaciones por Telegram (opcional)
  bot.py               # loop principal
  backtest.py          # backtesting con datos históricos públicos
tests/                 # tests unitarios (sin red)
```

## Correr los tests

```bash
pip install pytest
pytest tests/ -v
```

## Personalizar la estrategia

`src/strategy.py` tiene una única función de entrada (`generate_signal`) que recibe un
DataFrame de velas y devuelve una señal opcional. Si querés otra estrategia (grid trading,
mean reversion, breakout, etc.), reemplazá esa función — el resto del bot (riesgo, ejecución,
backtest) no necesita cambiar.

## Límites conocidos

- Backtest simplificado: no simula slippage, liquidación por apalancamiento, ni funding rate.
- Una posición por símbolo a la vez (no hace pirámide ni promedia entradas).
- Pensado para un solo símbolo por instancia; para varios símbolos, correr una instancia por
  símbolo con distintos `.env`.
