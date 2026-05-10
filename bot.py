from flask import Flask
from threading import Thread
import ccxt
import pandas as pd
import requests
import time

from config import *

# =========================
# WEB SERVER (KEEP ALIVE)
# =========================

app = Flask('')

@app.route('/')
def home():
    return "Bot running"

def run_web():
    app.run(host='0.0.0.0', port=3000)

def keep_alive():
    t = Thread(target=run_web)
    t.start()

# =========================
# BINANCE CONNECTION
# =========================

exchange = ccxt.bybit({
    'enableRateLimit': True
})

# =========================
# SETTINGS
# =========================

SYMBOLS = [
    'BTC/USDT',
    'ETH/USDT',
    'SOL/USDT',
    'BNB/USDT'
]

RISK_REWARD = 2

# =========================
# TELEGRAM
# =========================

def send_telegram(message):

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

    payload = {
        'chat_id': TELEGRAM_CHAT_ID,
        'text': message
    }

    requests.post(url, data=payload)

# =========================
# GET MARKET DATA
# =========================

def get_ohlcv(symbol, timeframe, limit=100):

    bars = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)

    df = pd.DataFrame(bars, columns=[
        'timestamp',
        'open',
        'high',
        'low',
        'close',
        'volume'
    ])

    return df

# =========================
# PREVIOUS DAY LEVELS
# =========================

def get_previous_day_levels(symbol):

    df = get_ohlcv(symbol, '1d', 3)

    yesterday = df.iloc[-2]

    return {
        'high': yesterday['high'],
        'low': yesterday['low']
    }

# =========================
# BREAKOUT CHECK
# =========================

def check_breakout(symbol):

    levels = get_previous_day_levels(symbol)

    high_level = levels['high']
    low_level = levels['low']

    df = get_ohlcv(symbol, '15m', 5)

    candle = df.iloc[-2]

    if candle['close'] > high_level:
        return 'bullish', high_level

    elif candle['close'] < low_level:
        return 'bearish', low_level

    return None, None

# =========================
# HAMMER DETECTION
# =========================

def is_hammer(candle):

    body = abs(candle['close'] - candle['open'])

    lower_wick = min(candle['open'], candle['close']) - candle['low']

    upper_wick = candle['high'] - max(candle['open'], candle['close'])

    if lower_wick > body * 2 and upper_wick < body:
        return True

    return False

# =========================
# ENGULFING
# =========================

def bullish_engulfing(prev, current):

    return (
        prev['close'] < prev['open'] and
        current['close'] > current['open'] and
        current['high'] > prev['high'] and
        current['low'] < prev['low']
    )

def bearish_engulfing(prev, current):

    return (
        prev['close'] > prev['open'] and
        current['close'] < current['open'] and
        current['high'] > prev['high'] and
        current['low'] < prev['low']
    )

# =========================
# ENTRY CHECK
# =========================

def check_entry(symbol, direction, level):

    df = get_ohlcv(symbol, '5m', 10)

    current = df.iloc[-2]
    previous = df.iloc[-3]

    price = current['close']

    distance = abs(price - level)

    # RETEST FILTER
    if distance > price * 0.002:
        return None

    # LONG SETUP
    if direction == 'bullish':

        if is_hammer(current):

            entry = current['high']
            stop = current['low']
            target = entry + ((entry - stop) * RISK_REWARD)

            return {
                'type': 'LONG',
                'entry': entry,
                'stop': stop,
                'target': target
            }

        if bullish_engulfing(previous, current):

            entry = previous['high']
            stop = current['low']
            target = entry + ((entry - stop) * RISK_REWARD)

            return {
                'type': 'LONG',
                'entry': entry,
                'stop': stop,
                'target': target
            }

    # SHORT SETUP
    if direction == 'bearish':

        if bearish_engulfing(previous, current):

            entry = previous['low']
            stop = current['high']
            target = entry - ((stop - entry) * RISK_REWARD)

            return {
                'type': 'SHORT',
                'entry': entry,
                'stop': stop,
                'target': target
            }

    return None

# =========================
# MAIN BOT LOOP
# =========================

def run_bot():

    print("BOT STARTED...")

    while True:

        try:

            for symbol in SYMBOLS:

                breakout, level = check_breakout(symbol)

                if breakout:

                    trade = check_entry(symbol, breakout, level)

                    if trade:

                        message = f"""
BREAK & BOUNCE SIGNAL

PAIR: {symbol}
TYPE: {trade['type']}

ENTRY: {trade['entry']}
STOP: {trade['stop']}
TARGET: {trade['target']}
"""

                        print(message)

                        send_telegram(message)

            time.sleep(30)

        except Exception as e:

            print("ERROR:", e)

            time.sleep(10)

# =========================
# START
# =========================

keep_alive()
run_bot()