
import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote

# =====================================
# SETTINGS
# =====================================

LOOKBACK = 20
ATR_PERIOD = 14
TOLERANCE_ATR = 0.2
RISK_REWARD = 2.0

st.set_page_config(
    page_title="NIFTY AI Signal",
    page_icon="📈",
    layout="wide"
)

# =====================================
# COMPLETED CANDLES
# =====================================

def get_completed_candles(df):

    df = df.copy()

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    now = pd.Timestamp.now(tz="UTC")

    # Upstox candle timestamp is treated as candle start.
    df["candle_end"] = (
        df["timestamp"] + pd.Timedelta(minutes=10)
    )

    df = df[
        df["candle_end"] <= now
    ].copy()

    df = df.drop(columns=["candle_end"])

    return df.sort_values(
        "timestamp"
    ).reset_index(drop=True)


# =====================================
# ATR CALCULATION
# =====================================

def calculate_atr(df, period=ATR_PERIOD):

    previous_close = df["close"].shift(1)

    tr1 = df["high"] - df["low"]

    tr2 = abs(
        df["high"] - previous_close
    )

    tr3 = abs(
        df["low"] - previous_close
    )

    true_range = pd.concat(
        [tr1, tr2, tr3], axis=1
    ).max(axis=1)

    return true_range.rolling(
        period, min_periods=1
    ).mean()


# =====================================
# SMALL RETEST CONFIRMATION
# =====================================


def small_retest_confirmation(reversal, first_candle, second_candle):

    reversal_body = abs(
        reversal["close"] - reversal["open"]
    )

    first_body = abs(
        first_candle["close"] - first_candle["open"]
    )

    second_body = abs(
        second_candle["close"] - second_candle["open"]
    )

    if reversal_body <= 0:
        return None

    # Both retest candle bodies must be <= 50%
    if first_body > reversal_body * 0.5:
        return None

    if second_body > reversal_body * 0.5:
        return None

    # BULLISH:
    # Red reversal + two green retest candles
    if (
        reversal["close"] < reversal["open"]
        and first_candle["close"] > first_candle["open"]
        and second_candle["close"] > second_candle["open"]
        and first_candle["close"] > reversal["close"]
        and second_candle["close"] > first_candle["close"]
    ):
        return "BULLISH_CONFIRMATION"

    # BEARISH:
    # Green reversal + two red retest candles
    if (
        reversal["close"] > reversal["open"]
        and first_candle["close"] < first_candle["open"]
        and second_candle["close"] < second_candle["open"]
        and first_candle["close"] < reversal["close"]
        and second_candle["close"] < first_candle["close"]
    ):
        return "BEARISH_CONFIRMATION"

    return None

# =====================================
# MAIN SIGNAL ENGINE
# =====================================

def generate_signal(df):

    df = df.copy().reset_index(drop=True)

    if len(df) < 2:
        return {
            "signal": "WAIT",
            "reason": "Waiting for market candles"
        }

    df["atr"] = calculate_atr(df)

    # Search newest reversal candles first.
    for i in range(len(df) - 1, 0, -1):

        reversal = df.iloc[i]
        previous = df.iloc[i - 1]

        atr = df["atr"].iloc[i]

        if pd.isna(atr) or atr <= 0:
            continue

        # Support and resistance before reversal
        history = df.iloc[
            max(0, i - LOOKBACK):i
        ]

        if history.empty:
            continue

        support = history["low"].min()
        resistance = history["high"].max()

        tolerance = atr * TOLERANCE_ATR

        # Candle measurements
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

        if reversal_range <= 0 or reversal_body <= 0:
            continue

        # Strong reversal: same size or bigger
        average_range = (
            df.iloc[max(0, i - 10):i]["high"] -
            df.iloc[max(0, i - 10):i]["low"]
        ).mean()

        if pd.isna(average_range):
            continue

        strong = (
            reversal_body >= previous_body
            and reversal_range >= previous_range
            and reversal_body >= reversal_range * 0.5
        )

        if not strong:
            continue

        # RED candle near support = bullish setup
        bullish = (
            reversal["close"] < reversal["open"]
            and reversal["low"] >= support - tolerance
            and reversal["low"] <= support + tolerance
        )

        # GREEN candle near resistance = bearish setup
        bearish = (
            reversal["close"] > reversal["open"]
            and reversal["high"] >= resistance - tolerance
            and reversal["high"] <= resistance + tolerance
        )

        if not bullish and not bearish:
            continue

        # Wait for confirmation without a candle limit
        
        # Wait for two consecutive retest candles
        for j in range(i + 1, len(df) - 1):

            first_candle = df.iloc[j]
            second_candle = df.iloc[j + 1]

            # Invalidate if reversal extreme breaks
            if (
                bullish
                and (
                    first_candle["low"] < reversal["low"]
                    or second_candle["low"] < reversal["low"]
                )
            ):
                return {
                    "signal": "WAIT",
                    "reason": "Bullish setup invalidated"
                }

            if (
                bearish
                and (
                    first_candle["high"] > reversal["high"]
                    or second_candle["high"] > reversal["high"]
                )
            ):
                return {
                    "signal": "WAIT",
                    "reason": "Bearish setup invalidated"
                }

            confirmation_type = small_retest_confirmation(
                reversal, first_candle, second_candle
            )

            if confirmation_type is None:
                continue

            # Entry after second retest candle closes
            entry = float(second_candle["close"])

            # CALL
            if (
                bullish
                and confirmation_type == "BULLISH_CONFIRMATION"
            ):

                stop_loss = float(reversal["low"])
                risk = entry - stop_loss

                if risk <= 0:
                    return {
                        "signal": "WAIT",
                        "reason": "Invalid CALL risk"
                    }

                return {
                    "signal": "CALL",
                    "reason": "Two bullish retest candles confirmed at support",
                    "entry": entry,
                    "stop_loss": stop_loss,
                    "target": entry + risk * RISK_REWARD,
                    "support": float(support),
                    "resistance": float(resistance),
                    "risk": risk
                }

            # PUT
            if (
                bearish
                and confirmation_type == "BEARISH_CONFIRMATION"
            ):

                stop_loss = float(reversal["high"])
                risk = stop_loss - entry

                if risk <= 0:
                    return {
                        "signal": "WAIT",
                        "reason": "Invalid PUT risk"
                    }

                return {
                    "signal": "PUT",
                    "reason": "Two bearish retest candles confirmed at resistance",
                    "entry": entry,
                    "stop_loss": stop_loss,
                    "target": entry - risk * RISK_REWARD,
                    "support": float(support),
                    "resistance": float(resistance),
                    "risk": risk
                }

            confirmation = df.iloc[j]

            # Invalidate if reversal extreme breaks
            if (
                bullish
                and confirmation["low"] < reversal["low"]
            ):
                return {
                    "signal": "WAIT",
                    "reason": "Bullish setup invalidated",
                    "support": float(support),
                    "resistance": float(resistance)
                }

            if (
                bearish
                and confirmation["high"] > reversal["high"]
            ):
                return {
                    "signal": "WAIT",
                    "reason": "Bearish setup invalidated",
                    "support": float(support),
                    "resistance": float(resistance)
                }

            confirmation_type = small_retest_confirmation(
                reversal, confirmation
            )

            if confirmation_type is None:
                continue

            entry = float(confirmation["close"])

            # CALL
            if (
                bullish
                and confirmation_type == "BULLISH_CONFIRMATION"
            ):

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

            # PUT
            if (
                bearish
                and confirmation_type == "BEARISH_CONFIRMATION"
            ):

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

        # Setup found, confirmation still pending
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


# =====================================
# UPSTOX DATA
# =====================================

def fetch_market_data():

    token = st.secrets.get(
        "UPSTOX_ACCESS_TOKEN"
    )

    if not token:
        raise ValueError(
            "Upstox access token is missing from Streamlit Secrets."
        )

    instrument = quote(
        "NSE_INDEX|Nifty 50", safe=""
    )

    url = (
        "https://api.upstox.com/v3/"
        "historical-candle/intraday/"
        + instrument + "/minutes/10"
    )

    headers = {
        "Accept": "application/json",
        "Authorization": "Bearer " + token
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    result = response.json()

    candles = result.get(
        "data", {}
    ).get("candles", [])

    if not candles:
        raise ValueError(
            "Upstox returned no market candles."
        )

    df = pd.DataFrame(
        candles,
        columns=[
            "timestamp",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "oi"
        ]
    )

    numeric_columns = [
        "open", "high", "low",
        "close", "volume", "oi"
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        )

    df = df.dropna(
        subset=[
            "timestamp", "open",
            "high", "low", "close"
        ]
    )

    return get_completed_candles(df)


# =====================================
# DASHBOARD
# =====================================

st.title("📈 NIFTY AI Trading Signal")

st.caption(
    "10-Minute NIFTY 50 | Upstox Market Data"
)

st.info(
    "Analysis only. No automatic trading orders are placed."
)

if st.button(
    "Fetch Market Data and Generate Signal",
    type="primary",
    use_container_width=True
):

    try:

        with st.spinner("Fetching NIFTY market data..."):

            df = fetch_market_data()

        st.success("Market data fetched successfully.")

        st.write(
            "Completed candles:", len(df)
        )

        if not df.empty:

            st.write(
                "Latest completed candle:",
                df["timestamp"].iloc[-1]
            )

            signal = generate_signal(df)

            st.divider()

            st.subheader("NIFTY AI Signal")

            if signal["signal"] == "CALL":

                st.success("🟢 CALL")

            elif signal["signal"] == "PUT":

                st.error("🔴 PUT")

            else:

                st.warning("🟡 WAIT")

            st.write(
                "**Reason:**",
                signal["reason"]
            )

            if signal["signal"] in ["CALL", "PUT"]:

                col1, col2, col3 = st.columns(3)

                col1.metric(
                    "Entry",
                    f'{signal["entry"]:.2f}'
                )

                col2.metric(
                    "Stop Loss",
                    f'{signal["stop_loss"]:.2f}'
                )

                col3.metric(
                    "Target",
                    f'{signal["target"]:.2f}'
                )

            if "support" in signal:
                st.write(
                    f'Support: {signal["support"]:.2f}'
                )

            if "resistance" in signal:
                st.write(
                    f'Resistance: {signal["resistance"]:.2f}'
                )

            st.divider()

            st.subheader("NIFTY Price Chart")

            chart_data = df.set_index(
                "timestamp"
            )[["close"]]

            st.line_chart(chart_data)

            st.subheader("Recent Completed Candles")

            st.dataframe(
                df.tail(10),
                use_container_width=True
            )

        else:

            st.warning(
                "No completed 10-minute candles available yet."
            )

    except Exception as e:

        st.error(
            f"Error: {str(e)}"
        )

else:

    st.info(
        "Press the button above to fetch NIFTY market data."
    )
