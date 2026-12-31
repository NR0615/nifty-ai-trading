
import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote


st.set_page_config(
    page_title="NIFTY AI",
    page_icon="📈",
    layout="wide"
)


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



def small_retest_confirmation(reversal, next_candle):
    reversal_body = abs(
        reversal["close"] - reversal["open"]
    )

    next_body = abs(
        next_candle["close"] - next_candle["open"]
    )

    if reversal_body <= 0:
        return None

    if next_body > reversal_body * 0.5:
        return None

    # Bullish confirmation
    if (
        reversal["close"] > reversal["open"]
        and next_candle["close"] > next_candle["open"]
    ):
        return "BULLISH_CONFIRMATION"

    # Bearish confirmation
    if (
        reversal["close"] < reversal["open"]
        and next_candle["close"] < next_candle["open"]
    ):
        return "BEARISH_CONFIRMATION"

    return None


def check_support_resistance(df, lookback=20):
    df = df.copy()

    if len(df) < lookback + 1:
        return None, None, None

    previous = df.iloc[-lookback-1:-1]

    support = previous["low"].min()
    resistance = previous["high"].max()

    high_low = df["high"] - df["low"]
    high_close = abs(df["high"] - df["close"].shift())
    low_close = abs(df["low"] - df["close"].shift())

    true_range = pd.concat(
        [high_low, high_close, low_close], axis=1
    ).max(axis=1)

    atr = true_range.rolling(14).mean().iloc[-1]

    tolerance = atr * 0.2

    return support, resistance, tolerance

st.title("📈 NIFTY AI Trading Assistant")
st.caption("NIFTY 50 | 10-minute candle analysis")

st.info("Waiting for market data connection.")

if st.button("🔄 Fetch NIFTY Market Data"):

    try:
        token = st.secrets["UPSTOX_ACCESS_TOKEN"]

        instrument = quote(
            "NSE_INDEX|Nifty 50", safe=""
        )

        url = (
            "https://api.upstox.com/v3/historical-candle/"
            f"intraday/{instrument}/minutes/10"
        )

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        }

        response = requests.get(
            url,
            headers=headers,
            timeout=20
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

                df = get_completed_candles(df)
                df = df.sort_values("timestamp")

                if df.empty:
                    st.warning(
                        "No completed 10-minute candles available."
                    )
                else:
                    st.success("Upstox connection successful!")

                    st.metric(
                        "Latest NIFTY Close",
                        f"{float(df.iloc[-1]['close']):,.2f}"
                    )

                    st.subheader("Recent completed candles")
                    st.dataframe(
                        df.tail(10),
                        use_container_width=True
                    )

                    st.line_chart(
                        df.set_index("timestamp")["close"]
                    )

            else:
                st.warning("No candle data received.")

        else:
            st.error(
                f"Upstox error: {response.status_code}"
            )
            st.write(response.text[:1000])

    except Exception as e:
        st.error(f"Connection problem: {e}")


st.divider()
st.subheader("AI Strategy")
st.write("""
- Strong bullish and bearish reversal candles
- Small retest confirmation below 50% candle range
- Completed 10-minute candles only
- Automatic support and resistance (next integration)
- EMA 20 / EMA 50 filter (next integration)
- Sideways market detection (next integration)
- CALL / PUT / WAIT (next integration)
""")
