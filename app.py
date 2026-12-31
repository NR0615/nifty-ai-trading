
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

    if next_body > reversal_body * 0.5:
        return None

    if (
        reversal["close"] > reversal["open"]
        and next_candle["close"] > next_candle["open"]
    ):
        return "BULLISH_CONFIRMATION"

    if (
        reversal["close"] < reversal["open"]
        and next_candle["close"] < next_candle["open"]
    ):
        return "BEARISH_CONFIRMATION"

    return None


def generate_signal(df):
    df = df.copy().reset_index(drop=True)

    if len(df) < 40:
        return {"signal": "WAIT",
                "reason": "Not enough completed candles"}

    df["atr"] = calculate_atr(df)

    # Last two completed candles
    reversal = df.iloc[-2]
    confirmation = df.iloc[-1]
    previous = df.iloc[-3]

    atr = df["atr"].iloc[-2]

    if pd.isna(atr) or atr <= 0:
        return {"signal": "WAIT",
                "reason": "ATR unavailable"}

    # Support and resistance from candles BEFORE reversal
    history = df.iloc[:-2].tail(LOOKBACK)

    support = history["low"].min()
    resistance = history["high"].max()

    tolerance = atr * TOLERANCE_ATR

    # Candle measurements
    reversal_body = abs(
        reversal["close"] - reversal["open"]
    )
    reversal_range = reversal["high"] - reversal["low"]

    previous_body = abs(
        previous["close"] - previous["open"]
    )
    previous_range = previous["high"] - previous["low"]

    average_range = (
        df.iloc[-12:-2]["high"] -
        df.iloc[-12:-2]["low"]
    ).mean()

    if reversal_range <= 0 or reversal_body <= 0:
        return {"signal": "WAIT",
                "reason": "Invalid reversal candle"}

    # Strong reversal definition
    strong = (
        reversal_body >= max(previous_body * 1.5, 0.01)
        and reversal_range >= previous_range * 1.2
        and reversal_range >= average_range * 1.2
        and reversal_body >= reversal_range * 0.5
    )

    if not strong:
        return {"signal": "WAIT",
                "reason": "No strong reversal candle"}

    # Small retest confirmation: body only
    confirmation_type = small_retest_confirmation(
        reversal, confirmation
    )

    if confirmation_type is None:
        return {"signal": "WAIT",
                "reason": "Small retest confirmation not found"}

    # Bullish setup near support
    near_support = (
        reversal["low"] >= support - tolerance
        and reversal["low"] <= support + tolerance
    )

    # Bearish setup near resistance
    near_resistance = (
        reversal["high"] >= resistance - tolerance
        and reversal["high"] <= resistance + tolerance
    )

    if (
        confirmation_type == "BULLISH_CONFIRMATION"
        and near_support
    ):
        entry = float(confirmation["close"])
        stop_loss = float(reversal["low"])
        risk = entry - stop_loss

        if risk <= 0:
            return {"signal": "WAIT",
                    "reason": "Invalid CALL risk"}

        return {
            "signal": "CALL",
            "reason": "Strong bullish reversal + small retest at support",
            "entry": entry,
            "stop_loss": stop_loss,
            "target": entry + risk * RISK_REWARD,
            "support": float(support),
            "resistance": float(resistance),
            "risk": risk
        }

    if (
        confirmation_type == "BEARISH_CONFIRMATION"
        and near_resistance
    ):
        entry = float(confirmation["close"])
        stop_loss = float(reversal["high"])
        risk = stop_loss - entry

        if risk <= 0:
            return {"signal": "WAIT",
                    "reason": "Invalid PUT risk"}

        return {
            "signal": "PUT",
            "reason": "Strong bearish reversal + small retest at resistance",
            "entry": entry,
            "stop_loss": stop_loss,
            "target": entry - risk * RISK_REWARD,
            "support": float(support),
            "resistance": float(resistance),
            "risk": risk
        }

    return {
        "signal": "WAIT",
        "reason": "Support/resistance confirmation missing",
        "support": float(support),
        "resistance": float(resistance)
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
