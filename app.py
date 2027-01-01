
import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote

st.set_page_config(page_title="NIFTY 50 AI Signals", layout="wide")

IST = "Asia/Kolkata"
INSTRUMENT = "NSE_INDEX|Nifty 50"


def get_candles():
    token = st.secrets.get("UPSTOX_ACCESS_TOKEN", "")

    if not token:
        raise ValueError("Add UPSTOX_ACCESS_TOKEN in Streamlit Secrets.")

    instrument = quote(INSTRUMENT, safe="")
    url = (
        "https://api.upstox.com/v3/historical-candle/intraday/"
        f"{instrument}/minutes/10"
    )

    response = requests.get(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        timeout=20
    )
    response.raise_for_status()

    candles = response.json()["data"]["candles"]

    df = pd.DataFrame(
        candles,
        columns=[
            "timestamp", "open", "high",
            "low", "close", "volume", "oi"
        ]
    )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(
        subset=["timestamp", "open", "high", "low", "close"]
    )

    df = df.sort_values("timestamp").drop_duplicates(
        "timestamp"
    )

    # Only completed 10-minute candles.
    now = pd.Timestamp.now(tz="UTC")

    df = df[
        df["timestamp"] + pd.Timedelta(minutes=10) <= now
    ].copy()

    df["time"] = df["timestamp"].dt.tz_convert(IST)

    return df.reset_index(drop=True)


def analyze(df):

    if df.empty:
        return {"signal": "WAIT", "reason": "Waiting for candles."}

    today = df["time"].iloc[-1].date()

    df = df[
        df["time"].dt.date == today
    ].reset_index(drop=True)

    first = df[
        (df["time"].dt.hour == 9) &
        (df["time"].dt.minute == 15)
    ]

    if first.empty:
        return {
            "signal": "WAIT",
            "reason": "Waiting for first 10-minute candle."
        }

    first_index = first.index[0]

    support = float(df.iloc[first_index]["low"])
    resistance = float(df.iloc[first_index]["high"])

    state = "RANGE"
    retest_candle = None

    for i in range(first_index + 1, len(df)):

        c = df.iloc[i]
        prev = df.iloc[i - 1]

        o = float(c["open"])
        h = float(c["high"])
        l = float(c["low"])
        close = float(c["close"])

        prev_high = float(prev["high"])
        prev_low = float(prev["low"])

        # ----------------------------------
        # RANGE: SUPPORT BOUNCE / RESISTANCE REJECTION
        # ----------------------------------

        if state == "RANGE":

            # CALL: touch support and close back inside range.
            if l <= support and close > support and close < resistance:

                if i + 1 < len(df):
                    confirm = df.iloc[i + 1]

                    if (
                        float(confirm["close"]) >
                        float(confirm["open"]) and
                        float(confirm["close"]) > h
                    ):

                        if i + 1 == len(df) - 1:
                            return {
                                "signal": "CALL",
                                "reason": "Support bounce confirmed.",
                                "support": support,
                                "resistance": resistance,
                                "entry": float(confirm["close"])
                            }

                continue

            # PUT: touch resistance and close back inside range.
            if h >= resistance and close < resistance and close > support:

                if i + 1 < len(df):
                    confirm = df.iloc[i + 1]

                    if (
                        float(confirm["close"]) <
                        float(confirm["open"]) and
                        float(confirm["close"]) < l
                    ):

                        if i + 1 == len(df) - 1:
                            return {
                                "signal": "PUT",
                                "reason": "Resistance rejection confirmed.",
                                "support": support,
                                "resistance": resistance,
                                "entry": float(confirm["close"])
                            }

                continue

            # Resistance breakout.
            if close > resistance:
                state = "CALL_BREAKOUT"
                continue

            # Support breakdown.
            if close < support:
                state = "PUT_BREAKOUT"
                continue

        # ----------------------------------
        # BULLISH BREAKOUT
        # ----------------------------------

        elif state == "CALL_BREAKOUT":

            if close <= resistance:
                state = "RANGE"
                continue

            if l <= resistance and close > resistance:
                state = "CALL_RETEST"
                retest_candle = c

        # ----------------------------------
        # BEARISH BREAKDOWN
        # ----------------------------------

        elif state == "PUT_BREAKOUT":

            if close >= support:
                state = "RANGE"
                continue

            if h >= support and close < support:
                state = "PUT_RETEST"
                retest_candle = c

        # ----------------------------------
        # CALL RETEST CONFIRMATION
        # ----------------------------------

        elif state == "CALL_RETEST":

            if close <= resistance:
                state = "RANGE"
                continue

            if (
                close > o and
                close > float(retest_candle["high"])
            ):

                if i == len(df) - 1:
                    return {
                        "signal": "CALL",
                        "reason": "Resistance breakout and bullish retest confirmed.",
                        "support": resistance,
                        "resistance": resistance,
                        "entry": close
                    }

                state = "RANGE"

        # ----------------------------------
        # PUT RETEST CONFIRMATION
        # ----------------------------------

        elif state == "PUT_RETEST":

            if close >= support:
                state = "RANGE"
                continue

            if (
                close < o and
                close < float(retest_candle["low"])
            ):

                if i == len(df) - 1:
                    return {
                        "signal": "PUT",
                        "reason": "Support breakdown and bearish retest confirmed.",
                        "support": support,
                        "resistance": support,
                        "entry": close
                    }

                state = "RANGE"

    reasons = {
        "RANGE": "Waiting for support bounce, resistance rejection or breakout.",
        "CALL_BREAKOUT": "Bullish breakout. Waiting for retest.",
        "PUT_BREAKOUT": "Bearish breakdown. Waiting for retest.",
        "CALL_RETEST": "Waiting for bullish confirmation.",
        "PUT_RETEST": "Waiting for bearish confirmation."
    }

    return {
        "signal": "WAIT",
        "reason": reasons.get(state, "Waiting for setup."),
        "support": support,
        "resistance": resistance
    }


# =====================================
# DASHBOARD
# =====================================

st.title("NIFTY 50 AI Trading Signals")

st.caption("10-minute Support, Resistance & Retest Strategy")

if st.button("Refresh Market Data", type="primary"):

    st.cache_data.clear()

try:
    df = get_candles()
    result = analyze(df)

    col1, col2 = st.columns(2)

    col1.metric(
        "Support",
        f'{result.get("support", 0):.2f}'
        if "support" in result else "Waiting"
    )

    col2.metric(
        "Resistance",
        f'{result.get("resistance", 0):.2f}'
        if "resistance" in result else "Waiting"
    )

    st.divider()

    signal = result["signal"]

    if signal == "CALL":
        st.success("🟢 CALL SIGNAL")
    elif signal == "PUT":
        st.error("🔴 PUT SIGNAL")
    else:
        st.warning("🟡 WAIT")

    st.write(result["reason"])

    if "entry" in result:
        st.metric("Signal Reference Price", f'{result["entry"]:.2f}')

    st.divider()

    st.subheader("Recent 10-Minute Candles")

    st.dataframe(
        df.tail(15)[
            ["time", "open", "high", "low", "close"]
        ],
        use_container_width=True,
        hide_index=True
    )

except Exception as e:
    st.error(f"Error: {e}")
