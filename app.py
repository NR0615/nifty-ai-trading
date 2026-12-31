import streamlit as st
import pandas as pd
import requests
from urllib.parse import quote
from datetime import date, timedelta
from zoneinfo import ZoneInfo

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

    # Assumes Upstox timestamps represent candle start times.
    df["candle_end"] = (
        df["timestamp"] + pd.Timedelta(minutes=10)
    )

    df = df[df["candle_end"] <= now].copy()
    df = df.drop(columns=["candle_end"])

    return df.sort_values("timestamp").reset_index(drop=True)


# =====================================
# ATR CALCULATION
# =====================================

def calculate_atr(df, period=ATR_PERIOD):
    previous_close = df["close"].shift(1)

    tr1 = df["high"] - df["low"]
    tr2 = abs(df["high"] - previous_close)
    tr3 = abs(df["low"] - previous_close)

    true_range = pd.concat(
        [tr1, tr2, tr3], axis=1
    ).max(axis=1)

    return true_range.rolling(
        period, min_periods=1
    ).mean()


# =====================================
# TWO-CANDLE RETEST CONFIRMATION
# =====================================


def two_candle_retest_confirmation(reversal, first_candle, second_candle):

    if (
        reversal["close"] < reversal["open"]
        and first_candle["close"] > first_candle["open"]
        and second_candle["close"] > second_candle["open"]
        and first_candle["close"] > reversal["close"]
        and second_candle["close"] > first_candle["close"]
    ):
        return "BULLISH_CONFIRMATION"

    if (
        reversal["close"] > reversal["open"]
        and first_candle["close"] < first_candle["open"]
        and second_candle["close"] < second_candle["open"]
        and first_candle["close"] < reversal["close"]
        and second_candle["close"] < first_candle["close"]
    ):
        return "BEARISH_CONFIRMATION"

    return None


def role_reversal_signal(df):

    if len(df) < 4:
        return None

    df = df.reset_index(drop=True)
    latest = df.iloc[-1]
    confirmation = df.iloc[-1]
    retest = df.iloc[-2]
    breakout = df.iloc[-3]

    # First candle of the trading session
    first = df.iloc[0]

    first_time = pd.Timestamp(first["timestamp"]).tz_convert(
        "Asia/Kolkata"
    )

    latest_time = pd.Timestamp(latest["timestamp"]).tz_convert(
        "Asia/Kolkata"
    )

    # Opening support/resistance uses BODY only.
    opening_support = min(first["open"], first["close"])
    opening_resistance = max(first["open"], first["close"])

    # Opening levels are valid until 10:45 AM.
    if latest_time.time() <= pd.Timestamp("10:45").time():
        support = float(opening_support)
        resistance = float(opening_resistance)
    else:
        history = df.iloc[-LOOKBACK-3:-3]

        if len(history) < LOOKBACK:
            return None

        support = float(history["low"].min())
        resistance = float(history["high"].max())

    atr = calculate_atr(df).iloc[-1]
    tolerance = float(atr) * TOLERANCE_ATR

    # Resistance breaks and becomes support.
    if (
        breakout["close"] > resistance
        and retest["low"] <= resistance + tolerance
        and retest["close"] > resistance
        and confirmation["close"] > confirmation["open"]
        and confirmation["close"] > retest["close"]
    ):
        entry = float(confirmation["close"])
        stop = float(retest["low"])
        risk = entry - stop

        if risk > 0:
            return {
                "signal": "CALL",
                "reason": "Resistance broken, retested as support, and confirmed by two candles",
                "entry": entry,
                "stop_loss": stop,
                "target": entry + risk * RISK_REWARD,
                "support": resistance,
                "resistance": resistance,
                "risk": risk,
                "setup": "Role Reversal"
            }

    # Support breaks and becomes resistance.
    if (
        breakout["close"] < support
        and retest["high"] >= support - tolerance
        and retest["close"] < support
        and confirmation["close"] < confirmation["open"]
        and confirmation["close"] < retest["close"]
    ):
        entry = float(confirmation["close"])
        stop = float(retest["high"])
        risk = stop - entry

        if risk > 0:
            return {
                "signal": "PUT",
                "reason": "Support broken, retested as resistance, and confirmed by two candles",
                "entry": entry,
                "stop_loss": stop,
                "target": entry - risk * RISK_REWARD,
                "support": support,
                "resistance": support,
                "risk": risk,
                "setup": "Role Reversal"
            }

    return None


# =====================================
# MAIN SIGNAL ENGINE
# =====================================

def generate_signal(df):
    df = df.copy().reset_index(drop=True)

    if len(df) < LOOKBACK + 2:
        return {
            "signal": "WAIT",
            "reason": "Waiting for enough market history to calculate levels"
        }

    df["atr"] = calculate_atr(df)

    role_signal = role_reversal_signal(df)

    if role_signal is not None:
        return role_signal

    # Continue with opening reversal logic...

    # =================================
    # OPENING REVERSAL: 9:15 AM TO 10:45 AM IST
    # =================================

    # This special one-candle confirmation is checked only for the
    # latest completed candle, and only if that candle finished by 10:45.
    latest = df.iloc[-1]
    latest_start = pd.Timestamp(latest["timestamp"])
    if latest_start.tzinfo is None:
        latest_start = latest_start.tz_localize("UTC")
    latest_start_ist = latest_start.tz_convert("Asia/Kolkata")
    latest_end_ist = latest_start_ist + pd.Timedelta(minutes=10)

    if (
        latest_start_ist.time() >= pd.Timestamp("09:15").time()
        and latest_end_ist.time() <= pd.Timestamp("10:45").time()
        and latest_start_ist.date() == latest_end_ist.date()
    ):
        opening_history = df.iloc[-LOOKBACK-1:-1]
        previous_opening_candle = df.iloc[-2]

        if len(opening_history) == LOOKBACK:
            opening_support = float(opening_history["low"].min())
            opening_resistance = float(opening_history["high"].max())
            opening_atr = float(df["atr"].iloc[-1])
            opening_tolerance = opening_atr * TOLERANCE_ATR

            opening_body = abs(float(latest["close"]) - float(latest["open"]))
            opening_range = float(latest["high"]) - float(latest["low"])
            previous_body = abs(
                float(previous_opening_candle["close"])
                - float(previous_opening_candle["open"])
            )
            previous_range = (
                float(previous_opening_candle["high"])
                - float(previous_opening_candle["low"])
            )

            # Keep the existing strong-candle requirements.
            opening_is_strong = (
                opening_body > 0
                and opening_range > 0
                and opening_body >= previous_body
                and opening_range >= previous_range
                and opening_body >= opening_range * 0.5
            )

            if opening_is_strong:
                # A strong GREEN candle reversing upward from latest support.
                if (
                    latest["close"] > latest["open"]
                    and latest["low"] >= opening_support - opening_tolerance
                    and latest["low"] <= opening_support + opening_tolerance
                ):
                    opening_entry = float(latest["close"])
                    opening_stop = float(latest["low"])
                    opening_risk = opening_entry - opening_stop
                    if opening_risk > 0:
                        return {
                            "signal": "CALL",
                            "reason": "Strong green opening-session candle reversed upward from the latest support (valid until 10:45 AM IST)",
                            "entry": opening_entry,
                            "stop_loss": opening_stop,
                            "target": opening_entry + opening_risk * RISK_REWARD,
                            "support": opening_support,
                            "resistance": opening_resistance,
                            "risk": opening_risk,
                            "setup": "Opening Reversal"
                        }

                # A strong RED candle reversing downward from latest resistance.
                if (
                    latest["close"] < latest["open"]
                    and latest["high"] >= opening_resistance - opening_tolerance
                    and latest["high"] <= opening_resistance + opening_tolerance
                ):
                    opening_entry = float(latest["close"])
                    opening_stop = float(latest["high"])
                    opening_risk = opening_stop - opening_entry
                    if opening_risk > 0:
                        return {
                            "signal": "PUT",
                            "reason": "Strong red opening-session candle reversed downward from the latest resistance (valid until 10:45 AM IST)",
                            "entry": opening_entry,
                            "stop_loss": opening_stop,
                            "target": opening_entry - opening_risk * RISK_REWARD,
                            "support": opening_support,
                            "resistance": opening_resistance,
                            "risk": opening_risk,
                            "setup": "Opening Reversal"
                        }

    # =================================
    # METHOD 1: BREAKOUT CONFIRMATION
    # =================================

    # Check the latest completed two-candle pair only.
    # This avoids returning an old historical breakout.
    j = len(df) - 2

    breakout = df.iloc[j]
    breakout_confirmation = df.iloc[j + 1]

    breakout_history = df.iloc[j - LOOKBACK:j]

    resistance = float(breakout_history["high"].max())
    support = float(breakout_history["low"].min())

    # Bullish breakout:
    # First candle closes above resistance.
    # Next candle is green and also closes above resistance.
    if (
        breakout["close"] > resistance
        and breakout_confirmation["close"] > breakout_confirmation["open"]
        and breakout_confirmation["close"] > resistance
    ):
        entry = float(breakout_confirmation["close"])
        stop_loss = float(breakout["low"])
        risk = entry - stop_loss

        if risk > 0:
            return {
                "signal": "CALL",
                "reason": "Red reversal at support followed by two rising green candles",
                "entry": entry,
                "stop_loss": stop_loss,
                "target": entry + risk * RISK_REWARD,
                "support": support,
                "resistance": resistance,
                "risk": risk,
                "setup": "Breakout"
            }

    # Bearish breakout:
    # First candle closes below support.
    # Next candle is red and also closes below support.
    if (
        breakout["close"] < support
        and breakout_confirmation["close"] < breakout_confirmation["open"]
        and breakout_confirmation["close"] < support
    ):
        entry = float(breakout_confirmation["close"])
        stop_loss = float(breakout["high"])
        risk = stop_loss - entry

        if risk > 0:
            return {
                "signal": "PUT",
                "reason": "Green reversal at resistance followed by two falling red candles",
                "entry": entry,
                "stop_loss": stop_loss,
                "target": entry - risk * RISK_REWARD,
                "support": support,
                "resistance": resistance,
                "risk": risk,
                "setup": "Breakout"
            }

    # =================================
    # METHOD 2: REVERSAL + TWO RETESTS
    # =================================

    # Search newest reversal setups first.
    for i in range(len(df) - 3, LOOKBACK, -1):
        reversal = df.iloc[i]
        previous = df.iloc[i - 1]

        history = df.iloc[i - LOOKBACK:i]

        support = float(history["low"].min())
        resistance = float(history["high"].max())

        atr = df["atr"].iloc[i]

        if pd.isna(atr) or atr <= 0:
            continue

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

        if reversal_body <= 0 or reversal_range <= 0:
            continue

        # Reversal body and total range must be
        # equal to or larger than the previous candle.
        strong = (
            reversal_body >= previous_body
            and reversal_range >= previous_range
            and reversal_body >= reversal_range * 0.5
        )

        if not strong:
            continue

        # Red reversal candle near support = bullish setup.
        bullish = (
            reversal["close"] < reversal["open"]
            and reversal["low"] >= support - tolerance
            and reversal["low"] <= support + tolerance
        )

        # Green reversal candle near resistance = bearish setup.
        bearish = (
            reversal["close"] > reversal["open"]
            and reversal["high"] >= resistance - tolerance
            and reversal["high"] <= resistance + tolerance
        )

        if not bullish and not bearish:
            continue

        # Wait for two consecutive completed retest candles.
        # No fixed candle-count limit is applied.
        for k in range(i + 1, len(df) - 1):
            first_candle = df.iloc[k]
            second_candle = df.iloc[k + 1]

            # The retest must still be at the latest rolling support /
            # resistance area, not an older level that has been replaced.
            # Use the most recent LOOKBACK completed candles at each step.
            first_level_history = df.iloc[max(0, k - LOOKBACK + 1):k + 1]
            second_level_history = df.iloc[max(0, k + 1 - LOOKBACK + 1):k + 2]

            if len(first_level_history) < LOOKBACK or len(second_level_history) < LOOKBACK:
                continue

            latest_support_first = float(first_level_history["low"].min())
            latest_resistance_first = float(first_level_history["high"].max())
            latest_support_second = float(second_level_history["low"].min())
            latest_resistance_second = float(second_level_history["high"].max())

            if bullish and (
                abs(latest_support_first - support) > tolerance
                or abs(latest_support_second - support) > tolerance
            ):
                break

            if bearish and (
                abs(latest_resistance_first - resistance) > tolerance
                or abs(latest_resistance_second - resistance) > tolerance
            ):
                break

            # Invalidate if price breaks the reversal extreme.
            if bullish and (
                first_candle["low"] < reversal["low"]
                or second_candle["low"] < reversal["low"]
            ):
                break

            if bearish and (
                first_candle["high"] > reversal["high"]
                or second_candle["high"] > reversal["high"]
            ):
                break

            confirmation_type = two_candle_retest_confirmation(
                reversal,
                first_candle,
                second_candle
            )

            if confirmation_type is None:
                continue

            # Entry after the second retest candle closes.
            entry = float(second_candle["close"])

            if (
                bullish
                and confirmation_type == "BULLISH_CONFIRMATION"
            ):
                stop_loss = float(reversal["low"])
                risk = entry - stop_loss

                if risk > 0:
                    return {
                        "signal": "CALL",
                        "reason": "Red reversal at support followed by two small rising green retest candles",
                        "entry": entry,
                        "stop_loss": stop_loss,
                        "target": entry + risk * RISK_REWARD,
                        "support": support,
                        "resistance": resistance,
                        "risk": risk,
                        "setup": "Reversal"
                    }

            if (
                bearish
                and confirmation_type == "BEARISH_CONFIRMATION"
            ):
                stop_loss = float(reversal["high"])
                risk = stop_loss - entry

                if risk > 0:
                    return {
                        "signal": "PUT",
                        "reason": "Green reversal at resistance followed by two small falling red retest candles",
                        "entry": entry,
                        "stop_loss": stop_loss,
                        "target": entry - risk * RISK_REWARD,
                        "support": support,
                        "resistance": resistance,
                        "risk": risk,
                        "setup": "Reversal"
                    }

        # Latest valid reversal setup is still waiting.
        return {
            "signal": "WAIT",
            "reason": (
                "Bullish reversal detected. Waiting for two qualifying green retest candles."
                if bullish else
                "Bearish reversal detected. Waiting for two qualifying red retest candles."
            ),
            "support": support,
            "resistance": resistance,
            "setup": "Reversal"
        }

    return {
        "signal": "WAIT",
        "reason": "No valid reversal or latest breakout confirmation found"
    }


# =====================================
# UPSTOX MARKET DATA
# =====================================

def fetch_market_data_for_date(selected_date):
    """Fetch NIFTY 50 10-minute candles for one historical trading date."""
    token = st.secrets.get("UPSTOX_ACCESS_TOKEN")

    if not token:
        raise ValueError(
            "Upstox access token is missing from Streamlit Secrets."
        )

    instrument = quote("NSE_INDEX|Nifty 50", safe="")
    date_text = selected_date.strftime("%Y-%m-%d")

    url = (
        "https://api.upstox.com/v3/historical-candle/"
        + instrument + "/minutes/10/"
        + date_text + "/" + date_text
    )

    headers = {
        "Accept": "application/json",
        "Authorization": "Bearer " + token
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()

    result = response.json()
    candles = result.get("data", {}).get("candles", [])

    if not candles:
        raise ValueError(
            "Upstox returned no candles for this date. "
            "Check that it was a trading day and try another date."
        )

    df = pd.DataFrame(
        candles,
        columns=[
            "timestamp", "open", "high", "low", "close",
            "volume", "oi"
        ]
    )

    for column in ["open", "high", "low", "close", "volume", "oi"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(
        subset=["timestamp", "open", "high", "low", "close"]
    )

    # Historical candles are already completed because the selected
    # trading date is in the past. Sort chronologically.
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.sort_values("timestamp").reset_index(drop=True)


def fetch_market_data():
    token = st.secrets.get("UPSTOX_ACCESS_TOKEN")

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
# STREAMLIT DASHBOARD
# =====================================

st.title("NIFTY AI Trading Signal")

st.caption(
    "NIFTY 50 | 10-minute candles | Upstox market data"
)

st.info(
    "Analysis and paper-trading support only. "
    "This app does not place automatic orders."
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

        st.write("Completed candles:", len(df))

        if df.empty:
            st.warning(
                "No completed 10-minute candles are available yet."
            )
        else:
            st.write(
                "Latest completed candle:",
                df["timestamp"].iloc[-1]
            )

            signal = generate_signal(df)

            st.divider()
            st.subheader("NIFTY AI Signal")

            if signal["signal"] == "CALL":
                st.success("CALL")
            elif signal["signal"] == "PUT":
                st.error("PUT")
            else:
                st.warning("WAIT")

            st.write("**Reason:**", signal["reason"])

            if "setup" in signal:
                st.write("**Setup type:**", signal["setup"])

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
            st.subheader("NIFTY Closing Price Chart")

            chart_data = df.set_index(
                "timestamp"
            )[["close"]]

            st.line_chart(chart_data)

            st.subheader("Recent Completed Candles")

            st.dataframe(
                df.tail(10),
                use_container_width=True
            )

    except Exception as e:
        st.error(f"Error: {str(e)}")

else:
    st.info(
        "Press the button above to fetch NIFTY market data."
    )


# =====================================
# OPTIONAL HISTORICAL DATE TEST
# =====================================

st.divider()
st.header("Optional: Test a Previous Trading Date")
st.caption(
    "Choose a past date to fetch that day's NIFTY 50 10-minute candles "
    "and evaluate the signal rules on the selected session."
)

india_today = date.today()
try:
    india_today = pd.Timestamp.now(tz="Asia/Kolkata").date()
except Exception:
    pass

default_test_date = india_today - timedelta(days=1)
selected_test_date = st.date_input(
    "Select historical date",
    value=default_test_date,
    max_value=default_test_date,
    help="Choose a previous date. Weekends and market holidays may have no data."
)

if st.button(
    "Test Selected Date",
    use_container_width=True
):
    try:
        with st.spinner("Fetching historical NIFTY candles..."):
            historical_df = fetch_market_data_for_date(selected_test_date)

        st.success(
            f"Historical data loaded for {selected_test_date.strftime('%d %b %Y')}."
        )
        st.write("Completed 10-minute candles:", len(historical_df))

        if not historical_df.empty:
            st.write(
                "First candle:",
                historical_df["timestamp"].iloc[0]
            )
            st.write(
                "Last candle:",
                historical_df["timestamp"].iloc[-1]
            )

            if len(historical_df) < LOOKBACK + 2:
                st.warning(
                    "There are not enough candles on this date to calculate "
                    "the current 20-candle support/resistance levels."
                )
            else:
                historical_signal = generate_signal(historical_df)

                st.subheader("Selected Date Signal Result")
                if historical_signal["signal"] == "CALL":
                    st.success("CALL")
                elif historical_signal["signal"] == "PUT":
                    st.error("PUT")
                else:
                    st.warning("WAIT")

                st.write("**Reason:**", historical_signal["reason"])
                if "setup" in historical_signal:
                    st.write("**Setup type:**", historical_signal["setup"])

                if historical_signal["signal"] in ["CALL", "PUT"]:
                    hcol1, hcol2, hcol3 = st.columns(3)
                    hcol1.metric("Entry", f"{historical_signal['entry']:.2f}")
                    hcol2.metric("Stop-loss", f"{historical_signal['stop_loss']:.2f}")
                    hcol3.metric("Target (1:2)", f"{historical_signal['target']:.2f}")

                st.line_chart(
                    historical_df.set_index("timestamp")[["close"]]
                )

        st.info(
            "This date test evaluates the strategy using the selected day's "
            "candles and reports the signal at the end of that data. It is not "
            "yet a full trade-by-trade backtest or a verified win-rate calculation."
        )

    except Exception as e:
        st.error(f"Historical date test failed: {e}")
