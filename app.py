
import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote


def get_completed_candles(df):
    df = df.copy()

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    now = pd.Timestamp.now(tz="UTC")

    df["candle_end"] = (
        df["timestamp"] + pd.Timedelta(minutes=10)
    )

    completed = df[
        df["candle_end"] <= now
    ].copy()

    return completed.drop(columns=["candle_end"])

st.set_page_config(page_title="NIFTY AI", page_icon="📈", layout="wide")

st.title("📈 NIFTY AI Trading Assistant")
st.caption("NIFTY 50 | 10-minute candles")


def small_retest_confirmation(reversal, next_candle):
    reversal_range = reversal["high"] - reversal["low"]
    next_range = next_candle["high"] - next_candle["low"]

    if reversal_range <= 0:
        return None

    if next_range >= reversal_range * 0.5:
        return None

    # Bullish small retest
    if (
        reversal["close"] > reversal["open"]
        and next_candle["close"] > next_candle["open"]
    ):
        return "BULLISH_CONFIRMATION"

    # Bearish small retest
    if (
        reversal["close"] < reversal["open"]
        and next_candle["close"] < next_candle["open"]
    ):
        return "BEARISH_CONFIRMATION"

    return None

if st.button("🔄 Fetch NIFTY Market Data"):
    try:
        token = st.secrets["UPSTOX_ACCESS_TOKEN"]

        instrument = quote("NSE_INDEX|Nifty 50", safe="")
        url = (
            "https://api.upstox.com/v3/historical-candle/"
            f"intraday/{instrument}/minutes/10"
        )

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        }

        response = requests.get(
            url, headers=headers, timeout=20
        )

        if response.status_code == 200:
            result = response.json()
            candles = result["data"]["candles"]

            if candles:
                df = pd.DataFrame(
                    candles,
                    columns=[
                        "timestamp", "open", "high",
                        "low", "close", "volume", "oi"
                    ]
                )

                df["timestamp"] = pd.to_datetime(df["timestamp"])
                df = df.sort_values("timestamp")

                st.success("Upstox connection successful!")

                st.metric(
                    "Latest NIFTY Close",
                    f"{float(df.iloc[-1]['close']):,.2f}"
                )

                st.subheader("Recent 10-minute candles")
                st.dataframe(df.tail(10), use_container_width=True)

                st.line_chart(
                    df.set_index("timestamp")["close"]
                )
            else:
                st.warning("No candle data received.")
        else:
            st.error(f"Upstox error: {response.status_code}")
            st.write(response.text[:1000])

    except Exception as e:
        st.error(f"Connection problem: {e}")

else:
    st.info("Tap Fetch NIFTY Market Data to test your connection.")
