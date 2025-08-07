from flask_socketio import SocketIO
from telegram_bot import send_telegram_message
from models import Signal, SessionLocal
import yfinance as yf
import pandas as pd
import ta
import time
import requests
import logging
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

# Set up logging for a clean output
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# ✅ 15 currency pairs
# This bot uses Yahoo Finance, so symbols should be in the 'USD=X' format.
symbols = [
    'EURUSD=X', 'GBPUSD=X', 'USDJPY=X', 'USDCHF=X', 'AUDUSD=X',
    'USDCAD=X', 'NZDUSD=X', 'EURGBP=X', 'EURJPY=X', 'GBPJPY=X',
    'CHFJPY=X', 'EURAUD=X', 'AUDJPY=X', 'CADJPY=X', 'NZDJPY=X'
]

# ✅ Auto Trade API URL
# This URL must match the endpoint of your Flask API.
# This URL is for running the Flask API locally on your machine.
AUTO_TRADE_URL = "http://127.0.0.1:5000/api/trade"

# ✅ Telegram Alert
def send_telegram(message):
    """
    Sends a message using a Telegram bot.
    """
    send_telegram_message(message)

# Save signal to database using SQLAlchemy session
def save_signal_to_db(symbol, signal_type, amount):
    session = SessionLocal()
    new_signal = Signal(symbol=symbol, signal_type=signal_type, amount=amount, timestamp=datetime.utcnow())
    session.add(new_signal)
    session.commit()
    session.close()

# ✅ Auto Trade Signal Sender
def send_auto_trade(symbol, signal):
    """
    Sends a POST request to the Flask API. 
    """
    # The Flask API expects 'symbol' and 'signal'.
    # The 'signal' must be 'call' or 'put', not 'BUY' or 'SELL'.
    # We convert 'BUY' to 'call' and 'SELL' to 'put'.
    api_signal = "call" if signal == "BUY" else "put"
    payload = {"symbol": symbol, "signal": api_signal, "amount": 10}
    try:
        response = requests.post(AUTO_TRADE_URL, json=payload)
        response.raise_for_status() # Raises an exception for bad status codes
        logging.info(f"Auto-trade signal sent: {payload}")
    except requests.exceptions.RequestException as e:
        logging.error(f"Auto Trade API Error: {e}")

# ✅ Generate Signal using TA strategies
def generate_signal(data):
    """
    Generates a trading signal using technical analysis (TA) indicators.
    """
    # Ensure 'close' is a 1D Series, not a DataFrame or 2D ndarray
    close = data['Close']
    # If it's a DataFrame or 2D, squeeze to 1D
    if isinstance(close, pd.DataFrame) or (hasattr(close, 'ndim') and close.ndim > 1):
        close = close.squeeze()
    # If it's still not a Series, convert to Series
    if not isinstance(close, pd.Series):
        close = pd.Series(close)

    # Calculate indicators like RSI and MACD
    rsi = ta.momentum.RSIIndicator(close).rsi()
    ema = ta.trend.EMAIndicator(close, window=20).ema_indicator()
    macd_data = ta.trend.MACD(close)
    bb = ta.volatility.BollingerBands(close)

    upper = bb.bollinger_hband()
    middle = bb.bollinger_mavg()
    lower = bb.bollinger_lband()

    latest_rsi = rsi.iloc[-1]
    latest_close = close.iloc[-1]
    latest_ema = ema.iloc[-1]
    latest_macd = macd_data.macd().iloc[-1]
    latest_upper = upper.iloc[-1]
    latest_lower = lower.iloc[-1]

    print(f"{latest_rsi=}, {latest_close=}, {latest_ema=}, {latest_macd=}, {latest_upper=}, {latest_lower=}")

    # BUY if RSI < 40 and MACD > 0
    if latest_rsi < 40 and latest_macd > 0:
        return "BUY"
    # SELL if RSI > 60 and MACD < 0
    elif latest_rsi > 60 and latest_macd < 0:
        return "SELL"
    return "WAIT"

# ✅ Main Loop
while True:
    logging.info(f"Checking 15 currency pairs at {datetime.now().strftime('%H:%M:%S')}...")
    for symbol in symbols:
        try:
            # Download data from Yahoo Finance at 1-minute intervals
            df = yf.download(symbol, period="1d", interval="1m", progress=False)
            df.dropna(inplace=True)
            
            # Ensure the DataFrame is not empty
            if df.empty:
                logging.warning(f"No data received for {symbol}. Skipping...")
                continue
                
            signal = generate_signal(df)

            logging.info(f"{symbol}: {signal}")
            if signal != "WAIT":
                # If there is a signal, send it to Telegram and the API
                msg = f"📊 Signal: {signal}\nPair: {symbol}\nTime: {datetime.now().strftime('%H:%M:%S')}"
                send_telegram(msg)
                send_auto_trade(symbol, signal)
                save_signal_to_db(symbol, signal, 10)  # Save to DB

        except Exception as e:
            logging.error(f"Error with {symbol}: {e}")

    time.sleep(60)  # Run the loop every 60 seconds
