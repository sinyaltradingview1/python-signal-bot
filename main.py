import os
import requests
import pandas as pd
import pandas_ta as ta
import json
import time
from datetime import datetime, timezone

# --- KONFIGURASI (diambil dari environment Render) ---
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

SYMBOL = "BTCUSDT"      # ganti dengan pair yang kamu mau
INTERVAL = "15m"        # timeframe: 1m, 5m, 15m, 1h, 4h, 1d, dll.
LIMIT = 100             # jumlah candle yang diambil
RSI_LENGTH = 14
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70

STATE_FILE = "/tmp/signal_state.json"

# ==================== FUNGSI ====================

def get_klines(symbol, interval, limit):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    df = pd.DataFrame(data, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base", "taker_buy_quote", "ignore"
    ])
    df["close"] = pd.to_numeric(df["close"])
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
    return df

def check_signal(df):
    rsi = ta.rsi(df["close"], length=RSI_LENGTH)
    # Ambil dua nilai terakhir
    prev_rsi = rsi.iloc[-2]
    last_rsi = rsi.iloc[-1]

    if pd.isna(prev_rsi) or pd.isna(last_rsi):
        return None, None

    # Sinyal: CROSSOVER
    if prev_rsi < RSI_OVERSOLD and last_rsi >= RSI_OVERSOLD:
        return "BUY", last_rsi
    elif prev_rsi > RSI_OVERBOUGHT and last_rsi <= RSI_OVERBOUGHT:
        return "SELL", last_rsi
    return None, last_rsi

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print("Telegram error:", e)

# ==================== MAIN ====================

def main():
    print(f"[{datetime.now(timezone.utc)}] Fetching {SYMBOL} {INTERVAL} ...")
    df = get_klines(SYMBOL, INTERVAL, LIMIT)
    action, rsi_val = check_signal(df)
    last_candle_time = df["open_time"].iloc[-1].isoformat()  # timestamp candle terakhir

    state = load_state()
    last_signal_key = state.get("last_signal_key", "")
    # Buat kunci unik dari simbol, aksi, dan timestamp candle
    new_key = f"{SYMBOL}_{action}_{last_candle_time}" if action else ""

    if action and new_key != last_signal_key:
        price = df["close"].iloc[-1]
        msg = (
            f"🚨 *Sinyal {action} {SYMBOL}*\n"
            f"Harga: {price:.2f} USD\n"
            f"RSI: {rsi_val:.1f}\n"
            f"TF: {INTERVAL}\n"
            f"Waktu Candle: {last_candle_time}"
        )
        send_telegram(msg)
        print(f"✅ Sinyal terkirim: {action}")
        state["last_signal_key"] = new_key
        save_state(state)
    else:
        print(f"ℹ️ Tidak ada sinyal baru. RSI={rsi_val:.1f}")

if __name__ == "__main__":
    main()