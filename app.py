
import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote

st.set_page_config(
    page_title="NIFTY AI Trading",
    page_icon="📈",
    layout="wide"
)

LOOKBACK = 20
ATR_PERIOD = 14
TOLERANCE_ATR = 0.2
RISK_REWARD = 2.0


def get_completed_candles(df):
    df = df.copy()
    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    now = pd.Timestamp.now(tz="UTC")
    df["candle_end"] = (
        df["timestamp"] + pd.Timedelta(minutes=10)
    )

    df = df[df["candle_end"] <= now].copy()
    return df.drop(columns=["candle_end"])


def calculate_atr(df, period=ATR_PERIOD):
    previous_close = df["close"].shift(1)

    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)

    return tr.rolling(period).mean()


def small_retest_confirmation(reversal, next_candle):

    reversal_body = abs(
        reversal["close"] - reversal["open"]
    )

    next_body = abs(
        next_candle["close"] - next_candle["open"]
    )

    if reversal_body <= 0:
        return None

    # Confirmation body must be 50% or smaller
    # Wicks are completely ignored.
    if next_body > reversal_body * 0.5:
        return None

    # RED reversal + GREEN confirmation = BULLISH
    if (
        reversal["close"] < reversal["open"]
        and next_candle["close"] > next_candle["open"]
    ):
        return "BULLISH_CONFIRMATION"

    # GREEN reversal + RED confirmation = BEARISH
    if (
        reversal["close"] > reversal["open"]
        and next_candle["close"] < next_candle["open"]
    ):
        return "BEARISH_CONFIRMATION"

    return None


def generate_signal(df):
    df = df.copy().reset_index(drop=True)

    if len(df) <= LOOKBACK:
        return {
            "signal": "WAIT",
            "reason": "Waiting for sufficient market history"
        }

    df["atr"] = calculate_atr(df)

    # Search from the newest candle backwards
    # to find the latest valid reversal setup.
    for i in range(len(df) - 1, LOOKBACK - 1, -1):

        reversal = df.iloc[i]
        previous = df.iloc[i - 1]

        atr = df["atr"].iloc[i]

        if pd.isna(atr) or atr <= 0:
            continue

        # Support and resistance before reversal
        history = df.iloc[i - LOOKBACK:i]

        support = history["low"].min()
        resistance = history["high"].max()

        tolerance = atr * TOLERANCE_ATR

        reversal_body = abs(
            reversal["close"] - reversal["open"]
        )

        reversal_range = (
            reversal["high"] - reversal["low"]
        )

        previous_body = abs(
            previous["close"] - previous["open"]
        )

        previous_range = (
            previous["high"] - previous["low"]
        )

        average_range = (
            df.iloc[i - 10:i]["high"] -
            df.iloc[i - 10:i]["low"]
        ).mean()

        if reversal_range <= 0 or reversal_body <= 0:
            continue

        # Strong reversal candle
        strong = (
            reversal_body >= max(previous_body * 1.5, 0.01)
            and reversal_range >= previous_range * 1.2
            and reversal_range >= average_range * 1.2
            and reversal_body >= reversal_range * 0.5
        )

        if not strong:
            continue

        # Identify reversal direction and location
        bullish = (
            reversal["close"] < reversal["open"]
            and reversal["low"] >= support - tolerance
            and reversal["low"] <= support + tolerance
        )

        bearish = (
            reversal["close"] > reversal["open"]
            and reversal["high"] >= resistance - tolerance
            and reversal["high"] <= resistance + tolerance
        )

        if not bullish and not bearish:
            continue

        # Keep waiting through every subsequent
        # completed candle until confirmation.
        for j in range(i + 1, len(df)):

            confirmation = df.iloc[j]

            # Invalidate setup if reversal extreme breaks
            if bullish and confirmation["low"] < reversal["low"]:
                return {
                    "signal": "WAIT",
                    "reason": "Bullish setup invalidated"
                }

            if bearish and confirmation["high"] > reversal["high"]:
                return {
                    "signal": "WAIT",
                    "reason": "Bearish setup invalidated"
                }

            confirmation_type = small_retest_confirmation(
                reversal, confirmation
            )

            if confirmation_type is None:
                continue

            entry = float(confirmation["close"])

            if bullish and confirmation_type == "BULLISH_CONFIRMATION":

                stop_loss = float(reversal["low"])
                risk = entry - stop_loss

                if risk <= 0:
                    return {
                        "signal": "WAIT",
                        "reason": "Invalid CALL risk"
                    }

                return {
                    "signal": "CALL",
                    "reason": "Bullish reversal confirmed at support",
                    "entry": entry,
                    "stop_loss": stop_loss,
                    "target": entry + risk * RISK_REWARD,
                    "support": float(support),
                    "resistance": float(resistance),
                    "risk": risk
                }

            if bearish and confirmation_type == "BEARISH_CONFIRMATION":

                stop_loss = float(reversal["high"])
                risk = stop_loss - entry

                if risk <= 0:
                    return {
                        "signal": "WAIT",
                        "reason": "Invalid PUT risk"
                    }

                return {
                    "signal": "PUT",
                    "reason": "Bearish reversal confirmed at resistance",
                    "entry": entry,
                    "stop_loss": stop_loss,
                    "target": entry - risk * RISK_REWARD,
                    "support": float(support),
                    "resistance": float(resistance),
                    "risk": risk
                }

        # Reversal found, but confirmation has not appeared.
        return {
            "signal": "WAIT",
            "reason": (
                "Strong bullish reversal detected. "
                "Waiting for confirmation."
                if bullish else
                "Strong bearish reversal detected. "
                "Waiting for confirmation."
            ),
            "support": float(support),
            "resistance": float(resistance)
        }

    return {
        "signal": "WAIT",
        "reason": "No valid strong reversal setup found"
    }


# Dashboard
st.title("📈 NIFTY AI Trading Assistant")
st.caption("NIFTY 50 | 10-minute candle strategy")

if st.button("🔄 Fetch Market Data and Generate Signal"):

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
            url, headers=headers, timeout=20
        )

        if response.status_code != 200:
            st.error(
                f"Upstox error: {response.status_code}"
            )
            st.write(response.text[:1000])

        else:
            candles = response.json()["data"]["candles"]

            if not candles:
                st.warning("No market candles received.")

            else:
                df = pd.DataFrame(
                    candles,
                    columns=[
                        "timestamp", "open", "high",
                        "low", "close", "volume", "oi"
                    ]
                )

                df = get_completed_candles(df)
                df = df.sort_values(
                    "timestamp"
                ).reset_index(drop=True)

                if len(df) < 40:
                    st.warning(
                        "Not enough completed candles for analysis."
                    )

                else:
                    result = generate_signal(df)

                    st.success(
                        "Market data received successfully!"
                    )

                    st.metric(
                        "Latest NIFTY Close",
                        f"{df.iloc[-1]['close']:,.2f}"
                    )

                    st.subheader("AI Signal")

                    signal = result["signal"]

                    if signal == "CALL":
                        st.success("🟢 CALL SIGNAL")
                    elif signal == "PUT":
                        st.error("🔴 PUT SIGNAL")
                    else:
                        st.warning("🟡 WAIT")

                    st.write("Reason:", result["reason"])

                    if signal in ["CALL", "PUT"]:
                        c1, c2, c3 = st.columns(3)

                        c1.metric(
                            "Entry",
                            f"{result['entry']:.2f}"
                        )
                        c2.metric(
                            "Stop Loss",
                            f"{result['stop_loss']:.2f}"
                        )
                        c3.metric(
                            "Target (1:2)",
                            f"{result['target']:.2f}"
                        )

                    if "support" in result:
                        st.write(
                            f"Support: {result['support']:.2f}"
                        )
                        st.write(
                            f"Resistance: {result['resistance']:.2f}"
                        )

                    st.subheader("Recent Completed Candles")
                    st.dataframe(
                        df.tail(10),
                        use_container_width=True
                    )

                    st.line_chart(
                        df.set_index("timestamp")["close"]
                    )

    except Exception as e:
        st.error(f"Error: {e}")

st.divider()
st.caption(
    "Analysis only. No automatic orders are placed."
)
