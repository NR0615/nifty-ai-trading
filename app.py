
import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime, date, timedelta, time
from zoneinfo import ZoneInfo
from urllib.parse import quote

# =========================================================
# CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="NIFTY AI Trading",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed"
)

IST = ZoneInfo("Asia/Kolkata")
API = "https://api.upstox.com"
INSTRUMENT = "NSE_INDEX|Nifty 50"
INTERVAL = 10
RR = 4.0

# =========================================================
# COLOURFUL DARK / LIGHT THEMES
# =========================================================

if "theme" not in st.session_state:
    st.session_state.theme = "Dark"

theme_choice = st.sidebar.radio(
    "🎨 Choose Dashboard Theme",
    ["Dark", "Light"],
    index=0 if st.session_state.theme == "Dark" else 1,
    horizontal=True
)
st.session_state.theme = theme_choice

if theme_choice == "Dark":
    bg = "#080F1F"
    panel = "#111D33"
    text = "#F4F7FF"
    muted = "#9EACC4"
    border = "#263957"
    accent = "#38BDF8"
    chart_grid = "#263957"
else:
    bg = "#F3F7FF"
    panel = "#FFFFFF"
    text = "#17243B"
    muted = "#64748B"
    border = "#D7E3F2"
    accent = "#0284C7"
    chart_grid = "#DCE6F2"

st.markdown(f"""
<style>
.stApp {{
    background:
        radial-gradient(ellipse at 8% 0%, rgba(56,189,248,.10), transparent 34%),
        radial-gradient(ellipse at 95% 8%, rgba(139,92,246,.09), transparent 30%),
        {bg};
    color: {text};
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, {panel}, {bg});
    border-right: 1px solid {border};
}}
h1, h2, h3, p, label {{ color: {text}; }}
h1 {{ letter-spacing: -0.035em; }}
.metric-card {{
    background: linear-gradient(145deg, {panel}, rgba(56,189,248,.055));
    border: 1px solid {border};
    border-radius: 18px;
    padding: 18px;
    margin: 5px 0;
    box-shadow: 0 8px 24px rgba(0,0,0,.10);
}}
.metric-label {{
    color: {muted};
    font-size: 12px;
    font-weight: 700;
    letter-spacing: .07em;
    text-transform: uppercase;
}}
.metric-value {{
    color: {text};
    font-size: 27px;
    font-weight: 800;
}}
.call-card {{
    background: linear-gradient(120deg, #064E3B 0%, #059669 55%, #10B981 100%);
    border: 1px solid rgba(110,231,183,.45);
    padding: 25px;
    border-radius: 20px;
    color: white;
    text-align: center;
    box-shadow: 0 10px 30px rgba(16,185,129,.18);
}}
.put-card {{
    background: linear-gradient(120deg, #7F1D1D 0%, #DC2626 55%, #F43F5E 100%);
    border: 1px solid rgba(253,164,175,.45);
    padding: 25px;
    border-radius: 20px;
    color: white;
    text-align: center;
    box-shadow: 0 10px 30px rgba(239,68,68,.18);
}}
.wait-card {{
    background: linear-gradient(120deg, #78350F 0%, #D97706 55%, #F59E0B 100%);
    border: 1px solid rgba(253,230,138,.45);
    padding: 25px;
    border-radius: 20px;
    color: white;
    text-align: center;
    box-shadow: 0 10px 30px rgba(245,158,11,.16);
}}
.small-note {{ color: {muted}; font-size: 12px; }}
div.stButton > button, div.stDownloadButton > button {{
    border-radius: 12px;
    font-weight: 750;
    border: 1px solid {border};
    transition: all .18s ease;
}}
div.stButton > button[kind="primary"] {{
    background: linear-gradient(110deg, #0284C7, #6366F1);
    color: #FFFFFF;
    border: 0;
}}
div.stButton > button:hover, div.stDownloadButton > button:hover {{
    border-color: {accent};
    box-shadow: 0 5px 18px rgba(56,189,248,.16);
    transform: translateY(-1px);
}}
button[data-baseweb="tab"] {{
    font-weight: 700;
}}
button[data-baseweb="tab"][aria-selected="true"] {{
    color: {accent};
}}
[data-testid="stMetric"] {{
    background: {panel};
    border: 1px solid {border};
    border-radius: 15px;
    padding: 13px 15px;
}}
[data-testid="stDataFrame"], [data-testid="stTable"] {{
    border: 1px solid {border};
    border-radius: 14px;
    overflow: hidden;
}}
hr {{ border-color: {border}; }}
</style>
""", unsafe_allow_html=True)

# =========================================================
# HEADER
# =========================================================

st.title("📈 NIFTY AI TRADING")
st.caption("NIFTY 50 | 10-Minute Support, Resistance & Retest System")

now = datetime.now(IST)

st.markdown(
    f"**Date:** {now.strftime('%d %B %Y')}  |  "
    f"**Time:** {now.strftime('%I:%M:%S %p')} IST"
)

# =========================================================
# UPSTOX AUTHENTICATION
# =========================================================

def get_token():
    try:
        return st.secrets["UPSTOX_ACCESS_TOKEN"]
    except Exception:
        return ""

def get_headers():
    token = get_token()
    if not token:
        raise ValueError(
            "Upstox access token is missing. Add it in Streamlit Secrets."
        )
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

# =========================================================
# CANDLE DATA FUNCTIONS
# =========================================================

def normalize_candles(raw):
    if not raw:
        return pd.DataFrame()

    df = pd.DataFrame(
        raw,
        columns=[
            "timestamp", "open", "high", "low",
            "close", "volume", "oi"
        ]
    )

    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["timestamp"] = df["timestamp"].dt.tz_convert(IST)

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["timestamp", "open", "high", "low", "close"])
    df = df.sort_values("timestamp").drop_duplicates("timestamp")
    df = df.reset_index(drop=True)

    return df

@st.cache_data(ttl=20, show_spinner=False)
def get_live_candles(token, refresh_key):
    url = (
        f"{API}/v3/historical-candle/intraday/"
        f"{quote(INSTRUMENT, safe='')}/minutes/10"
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

    raw = response.json().get("data", {}).get("candles", [])
    return normalize_candles(raw)

def get_historical_chunk(token, start_date, end_date):
    url = (
        f"{API}/v3/historical-candle/"
        f"{quote(INSTRUMENT, safe='')}/minutes/10/"
        f"{end_date.isoformat()}/{start_date.isoformat()}"
    )

    response = requests.get(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        timeout=30
    )
    response.raise_for_status()

    raw = response.json().get("data", {}).get("candles", [])
    return normalize_candles(raw)

def get_historical_data(token, start_date, end_date):
    frames = []
    current = start_date

    while current <= end_date:
        chunk_end = min(current + timedelta(days=27), end_date)

        chunk = get_historical_chunk(token, current, chunk_end)

        if not chunk.empty:
            frames.append(chunk)

        current = chunk_end + timedelta(days=1)

    if not frames:
        return pd.DataFrame()

    return (
        pd.concat(frames)
        .drop_duplicates("timestamp")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )

# =========================================================
# COMPLETED CANDLES ONLY
# =========================================================

def style_signed_numbers(value):
    """Colour positive numeric values green and negative values red."""
    if pd.isna(value) or not isinstance(value, (int, float)):
        return ""
    if value > 0:
        return "color: #10B981; font-weight: 700;"
    if value < 0:
        return "color: #EF4444; font-weight: 700;"
    return ""

def completed_candles(df):
    if df.empty:
        return df

    current_time = pd.Timestamp.now(tz=IST)
    candle_end = df["timestamp"] + pd.Timedelta(minutes=10)

    return df.loc[candle_end <= current_time].copy().reset_index(drop=True)

# =========================================================
# STRATEGY ENGINE
# =========================================================



def find_setups(day_df):
    if day_df.empty:
        return []

    df = day_df.sort_values("timestamp").reset_index(drop=True)

    opening = df[
        (df["timestamp"].dt.hour == 9) &
        (df["timestamp"].dt.minute == 15)
    ]

    if opening.empty:
        return []

    first_index = opening.index[0]
    first = df.iloc[first_index]

    # Initial support and resistance from first candle wicks
    support = float(first["low"])
    resistance = float(first["high"])

    breakout_index = None
    breakdown_index = None

    breakout_level = None
    breakdown_level = None

    pending = None
    signals = []

    # -----------------------------------------
    # Main candle analysis
    # -----------------------------------------

    for i in range(first_index + 1, len(df)):

        candle = df.iloc[i]

        o = float(candle["open"])
        h = float(candle["high"])
        l = float(candle["low"])
        c = float(candle["close"])

        bullish = c > o
        bearish = c < o

        # -----------------------------------------
        # Identify confirmed swing levels
        # One completed candle on each side
        # -----------------------------------------

        if i >= first_index + 2:

            left = df.iloc[i - 2]
            middle = df.iloc[i - 1]
            right = df.iloc[i]

            left_high = float(left["high"])
            middle_high = float(middle["high"])
            right_high = float(right["high"])

            left_low = float(left["low"])
            middle_low = float(middle["low"])
            right_low = float(right["low"])

            # Confirmed swing high = new resistance
            if (
                middle_high > left_high
                and middle_high >= right_high
                and breakout_index is None
            ):
                resistance = middle_high

            # Confirmed swing low = new support
            if (
                middle_low < left_low
                and middle_low <= right_low
                and breakdown_index is None
            ):
                support = middle_low

        # -----------------------------------------
        # Confirm previous setup
        # Confirmation only on next candle
        # -----------------------------------------

        if pending is not None:

            if pending["direction"] == "CALL":

                if bullish and c > pending["high"]:

                    entry = c
                    sl = pending["stop"]

                    if sl < entry:

                        signals.append({
                            "signal": "CALL",
                            "setup": pending["type"],
                            "entry": entry,
                            "stop": sl,
                            "target": entry + RR * (entry - sl),
                            "setup_time": pending["time"],
                            "confirmation_time": candle["timestamp"],
                            "support": support,
                            "resistance": resistance
                        })

            elif pending["direction"] == "PUT":

                if bearish and c < pending["low"]:

                    entry = c
                    sl = pending["stop"]

                    if sl > entry:

                        signals.append({
                            "signal": "PUT",
                            "setup": pending["type"],
                            "entry": entry,
                            "stop": sl,
                            "target": entry - RR * (sl - entry),
                            "setup_time": pending["time"],
                            "confirmation_time": candle["timestamp"],
                            "support": support,
                            "resistance": resistance
                        })

            pending = None
            continue

        # -----------------------------------------
        # Resistance breakout
        # Broken resistance becomes support
        # -----------------------------------------

        if breakout_index is None and breakdown_index is None:

            if c > resistance:

                breakout_level = resistance
                support = breakout_level

                breakout_index = i
                breakdown_index = None

                continue

            # -----------------------------------------
            # Support breakdown
            # Broken support becomes resistance
            # -----------------------------------------

            if c < support:

                breakdown_level = support
                resistance = breakdown_level

                breakdown_index = i
                breakout_index = None

                continue

        # -----------------------------------------
        # New support retest after breakout
        # CALL setup
        # -----------------------------------------

        if breakout_index is not None and i > breakout_index:

            if l <= breakout_level and c > breakout_level:

                pending = {
                    "direction": "CALL",
                    "type": "Resistance breakout - New support retest",
                    "high": h,
                    "low": l,
                    "stop": l,
                    "time": candle["timestamp"]
                }

                breakout_index = None
                breakout_level = None

                continue

            # Failed breakout
            if c < breakout_level:

                resistance = breakout_level
                breakout_index = None
                breakout_level = None

        # -----------------------------------------
        # New resistance retest after breakdown
        # PUT setup
        # -----------------------------------------

        if breakdown_index is not None and i > breakdown_index:

            if h >= breakdown_level and c < breakdown_level:

                pending = {
                    "direction": "PUT",
                    "type": "Support breakdown - New resistance retest",
                    "high": h,
                    "low": l,
                    "stop": h,
                    "time": candle["timestamp"]
                }

                breakdown_index = None
                breakdown_level = None

                continue

            # Failed breakdown
            if c > breakdown_level:

                support = breakdown_level
                breakdown_index = None
                breakdown_level = None

        # -----------------------------------------
        # Dynamic support bounce = CALL
        # -----------------------------------------

        if (
            l <= support
            and c > support
            and c <= resistance
        ):

            pending = {
                "direction": "CALL",
                "type": "Dynamic support bounce",
                "high": h,
                "low": l,
                "stop": l,
                "time": candle["timestamp"]
            }

            continue

        # -----------------------------------------
        # Dynamic resistance rejection = PUT
        # -----------------------------------------

        if (
            h >= resistance
            and c < resistance
            and c >= support
        ):

            pending = {
                "direction": "PUT",
                "type": "Dynamic resistance rejection",
                "high": h,
                "low": l,
                "stop": h,
                "time": candle["timestamp"]
            }

            continue

    return signals

               
    
def find_opening_level_breakout_retest_setups(day_df):
    """
    Independent full-day breakout/breakdown and retest engine for the
    immutable first 10-minute candle high and low.
    """
    if day_df.empty:
        return []

    df = day_df.sort_values("timestamp").reset_index(drop=True)
    opening = df[
        (df["timestamp"].dt.hour == 9) &
        (df["timestamp"].dt.minute == 15)
    ]
    if opening.empty:
        return []

    first_index = opening.index[0]
    first = df.iloc[first_index]
    opening_resistance = float(first["high"])
    opening_support = float(first["low"])

    breakout_index = None
    breakdown_index = None
    pending = None
    signals = []

    for i in range(first_index + 1, len(df)):
        candle = df.iloc[i]
        o, h, l, c = map(float, (
            candle["open"], candle["high"], candle["low"], candle["close"]
        ))
        bullish = c > o
        bearish = c < o

        # Confirm a retest on the candle immediately after the retest candle.
        if pending is not None:
            if pending["direction"] == "CALL" and bullish and c > pending["high"]:
                entry = c
                stop = pending["low"]
                if stop < entry:
                    signals.append({
                        "signal": "CALL",
                        "setup": "Opening resistance breakout - retest of fixed opening resistance",
                        "entry": entry,
                        "stop": stop,
                        "target": entry + RR * (entry - stop),
                        "setup_time": pending["time"],
                        "confirmation_time": candle["timestamp"],
                        "support": opening_support,
                        "resistance": opening_resistance
                    })
            elif pending["direction"] == "PUT" and bearish and c < pending["low"]:
                entry = c
                stop = pending["high"]
                if stop > entry:
                    signals.append({
                        "signal": "PUT",
                        "setup": "Opening support breakdown - retest of fixed opening support",
                        "entry": entry,
                        "stop": stop,
                        "target": entry - RR * (stop - entry),
                        "setup_time": pending["time"],
                        "confirmation_time": candle["timestamp"],
                        "support": opening_support,
                        "resistance": opening_resistance
                    })
            pending = None
            continue

        # Wait for a close beyond the permanent opening level.
        if breakout_index is None and breakdown_index is None:
            if c > opening_resistance:
                breakout_index = i
                continue
            if c < opening_support:
                breakdown_index = i
                continue

        # Opening resistance becomes a retest level after a confirmed breakout.
        if breakout_index is not None and i > breakout_index:
            if l <= opening_resistance and c > opening_resistance:
                pending = {
                    "direction": "CALL",
                    "high": h,
                    "low": l,
                    "time": candle["timestamp"]
                }
                breakout_index = None
                continue
            # A close back below the level invalidates this breakout attempt.
            if c < opening_resistance:
                breakout_index = None

        # Opening support becomes a retest level after a confirmed breakdown.
        if breakdown_index is not None and i > breakdown_index:
            if h >= opening_support and c < opening_support:
                pending = {
                    "direction": "PUT",
                    "high": h,
                    "low": l,
                    "time": candle["timestamp"]
                }
                breakdown_index = None
                continue
            # A close back above the level invalidates this breakdown attempt.
            if c > opening_support:
                breakdown_index = None

    return signals


def find_opening_rejection_setups(day_df):
    """
    Opening-range support/resistance pullback strategy.
    Opening levels are valid for this special pattern only through
    the 10:05 candle timestamp. A strong confirmation candle is required.
    """
    if day_df.empty:
        return []

    df = day_df.sort_values("timestamp").reset_index(drop=True)
    opening = df[
        (df["timestamp"].dt.hour == 9) &
        (df["timestamp"].dt.minute == 15)
    ]
    if opening.empty:
        return []

    first_index = opening.index[0]
    first = df.iloc[first_index]
    opening_high = float(first["high"])
    opening_low = float(first["low"])
    opening_range = max(opening_high - opening_low, 0.0)
    tolerance = max(opening_range * 0.05, 1.0)

    # States: 0 = waiting for first move, 1 = waiting for return,
    # 2 = waiting for strong confirmation.
    call_state = 0
    put_state = 0
    call_pullback = None
    put_pullback = None

    # Additional PUT pattern: price starts at opening support, travels
    # to opening resistance, then a strong bearish candle rejects it.
    support_to_resistance_put_started = False
    support_to_resistance_start_time = None

    signals = []

    for i in range(first_index + 1, len(df)):
        candle = df.iloc[i]
        ts = candle["timestamp"]

        # Opening-candle pattern expires after the 10:05 candle timestamp.
        if ts.time() > time(10, 5):
            break

        o, h, l, c = map(float, (
            candle["open"], candle["high"], candle["low"], candle["close"]
        ))
        candle_range = max(h - l, 0.0)
        body = abs(c - o)
        body_ratio = body / candle_range if candle_range > 0 else 0.0
        close_position = (c - l) / candle_range if candle_range > 0 else 0.0

        strong_bullish = (
            c > o
            and body_ratio >= 0.60
            and close_position >= 0.75
        )
        strong_bearish = (
            c < o
            and body_ratio >= 0.60
            and close_position <= 0.25
        )

        # CALL sequence:
        # 1) Test/start near opening support and move upward without
        #    reaching opening resistance.
        # 2) Return to opening support.
        # 3) Strong bullish candle closes above pullback candle high.
        if call_state == 0:
            if (
                (abs(o - opening_low) <= tolerance or l <= opening_low + tolerance)
                and c > opening_low
                and h < opening_high
                and c > o
            ):
                call_state = 1

        elif call_state == 1:
            if l <= opening_low + tolerance and c > opening_low:
                call_pullback = {
                    "high": h,
                    "low": l,
                    "time": ts
                }
                call_state = 2

        elif call_state == 2:
            if strong_bullish and c > call_pullback["high"]:
                entry = c
                sl = call_pullback["low"]
                if sl < entry:
                    signals.append({
                        "signal": "CALL",
                        "setup": "Opening support - return and strong bullish pullback",
                        "entry": entry,
                        "stop": sl,
                        "target": entry + RR * (entry - sl),
                        "setup_time": call_pullback["time"],
                        "confirmation_time": ts,
                        "support": opening_low,
                        "resistance": opening_high
                    })
                call_state = 0
                call_pullback = None

        # Additional PUT sequence:
        # 1) Price starts near opening support after the first candle.
        # 2) Price moves up and reaches opening resistance.
        # 3) A strong bearish candle rejects resistance and closes below it.
        if not support_to_resistance_put_started:
            if (
                (abs(o - opening_low) <= tolerance or l <= opening_low + tolerance)
                and c > opening_low
            ):
                support_to_resistance_put_started = True
                support_to_resistance_start_time = ts

        elif (
            h >= opening_high - tolerance
            and c < opening_high
            and strong_bearish
        ):
            entry = c
            sl = h
            if sl > entry:
                signals.append({
                    "signal": "PUT",
                    "setup": "Opening support-to-resistance move - strong bearish rejection",
                    "entry": entry,
                    "stop": sl,
                    "target": entry - RR * (sl - entry),
                    "setup_time": support_to_resistance_start_time,
                    "confirmation_time": ts,
                    "support": opening_low,
                    "resistance": opening_high
                })
            support_to_resistance_put_started = False
            support_to_resistance_start_time = None

        # PUT sequence (mirror image):
        # 1) Test/start near opening resistance and move downward without
        #    reaching opening support.
        # 2) Return to opening resistance.
        # 3) Strong bearish candle closes below pullback candle low.
        if put_state == 0:
            if (
                (abs(o - opening_high) <= tolerance or h >= opening_high - tolerance)
                and c < opening_high
                and l > opening_low
                and c < o
            ):
                put_state = 1

        elif put_state == 1:
            if h >= opening_high - tolerance and c < opening_high:
                put_pullback = {
                    "high": h,
                    "low": l,
                    "time": ts
                }
                put_state = 2

        elif put_state == 2:
            if strong_bearish and c < put_pullback["low"]:
                entry = c
                sl = put_pullback["high"]
                if sl > entry:
                    signals.append({
                        "signal": "PUT",
                        "setup": "Opening resistance - return and strong bearish pullback",
                        "entry": entry,
                        "stop": sl,
                        "target": entry - RR * (sl - entry),
                        "setup_time": put_pullback["time"],
                        "confirmation_time": ts,
                        "support": opening_low,
                        "resistance": opening_high
                    })
                put_state = 0
                put_pullback = None

    return signals

def get_all_setups(day_df):
    # Each engine is independent: mutable dynamic levels never overwrite
    # the permanent first-candle levels used by the opening-level engine.
    signals = (
        find_setups(day_df)
        + find_opening_rejection_setups(day_df)
        + find_opening_level_breakout_retest_setups(day_df)
    )
    signals = sorted(signals, key=lambda item: item["confirmation_time"])
    return signals[:3]


# =========================================================
# DAILY BACKTEST ENGINE
# =========================================================

def simulate_trade(day_df, setup):
    entry_time = pd.Timestamp(setup["confirmation_time"])
    entry = float(setup["entry"])
    stop = float(setup["stop"])
    target = float(setup["target"])
    direction = setup["signal"]

    after_entry = day_df[
        day_df["timestamp"] > entry_time
    ].copy()

    result = "EOD"
    exit_price = None
    exit_time = None

    for _, candle in after_entry.iterrows():
        high = float(candle["high"])
        low = float(candle["low"])

        if direction == "CALL":
            stop_hit = low <= stop
            target_hit = high >= target
        else:
            stop_hit = high >= stop
            target_hit = low <= target

        # Conservative assumption if both hit in same candle.
        if stop_hit:
            result = "LOSS"
            exit_price = stop
            exit_time = candle["timestamp"]
            break

        if target_hit:
            result = "WIN"
            exit_price = target
            exit_time = candle["timestamp"]
            break

    if exit_price is None:
        last = day_df.iloc[-1]
        exit_price = float(last["close"])
        exit_time = last["timestamp"]

        if direction == "CALL":
            pnl = exit_price - entry
        else:
            pnl = entry - exit_price

        result = "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "BREAKEVEN"

    if result == "WIN":
        pnl = abs(target - entry)
    elif result == "LOSS":
        pnl = -abs(entry - stop)

    return {
        "Date": entry_time.strftime("%Y-%m-%d"),
        "Signal": direction,
        "Setup": setup["setup"],
        "Entry Time": entry_time.strftime("%H:%M"),
        "Exit Time": exit_time.strftime("%H:%M"),
        "Entry": round(entry, 2),
        "Stop Loss": round(stop, 2),
        "Target": round(target, 2),
        "Exit Price": round(exit_price, 2),
        "Result": result,
        "P&L Points": round(pnl, 2),
        "_exit_timestamp": exit_time
    }

def run_backtest(df):
    if df.empty:
        return pd.DataFrame()

    df = df.copy()
    df["date"] = df["timestamp"].dt.date

    trades = []

    for _, day_df in df.groupby("date", sort=True):
        day_df = day_df.sort_values("timestamp").reset_index(drop=True)

        setups = get_all_setups(day_df)
        last_exit_time = None

        for setup in setups:
            entry_time = pd.Timestamp(setup["confirmation_time"])

            # Do not open a new trade while the previous trade is active.
            if last_exit_time is not None and entry_time <= last_exit_time:
                continue

            trade = simulate_trade(day_df, setup)

            if trade:
                trade["_exit_timestamp"] = pd.Timestamp(
                    trade.pop("_exit_timestamp")
                )
                last_exit_time = trade["_exit_timestamp"]
                trades.append(trade)

    results = pd.DataFrame(trades)

    if not results.empty:
        results = results.drop(columns=["_exit_timestamp"], errors="ignore")

    return results


# =========================================================
# EXPIRED OPTION DATA (PREMIUM BACKTEST)
# =========================================================

UPSTOX_V2 = "https://api.upstox.com/v2"

@st.cache_data(ttl=3600, show_spinner=False)
def get_expired_expiries(token):
    response = requests.get(
        f"{UPSTOX_V2}/expired-instruments/expiries",
        params={"instrument_key": INSTRUMENT},
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout=30
    )
    if response.status_code in (401, 403) or "UDAPI1149" in response.text:
        raise ValueError(
            "Upstox expired-instrument data is restricted to the Upstox Plus plan. "
            "Enable Plus access for this API, then refresh the app."
        )
    response.raise_for_status()
    return sorted(pd.to_datetime(response.json().get("data", []), errors="coerce").dropna().date)

@st.cache_data(ttl=86400, show_spinner=False)
def get_expired_option_contracts(token, expiry_date):
    response = requests.get(
        f"{UPSTOX_V2}/expired-instruments/option/contract",
        params={"instrument_key": INSTRUMENT, "expiry_date": expiry_date},
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout=30
    )
    if response.status_code in (401, 403) or "UDAPI1149" in response.text:
        raise ValueError(
            "Upstox expired option contracts require the Upstox Plus plan."
        )
    response.raise_for_status()
    return response.json().get("data", [])

@st.cache_data(ttl=86400, show_spinner=False)
def get_expired_option_candles(token, instrument_key, trade_date):
    url = (
        f"{UPSTOX_V2}/expired-instruments/historical-candle/"
        f"{quote(instrument_key, safe='')}/5minute/{trade_date}/{trade_date}"
    )
    response = requests.get(
        url,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout=30
    )
    if response.status_code in (401, 403) or "UDAPI1149" in response.text:
        raise ValueError(
            "Upstox expired option candles require the Upstox Plus plan."
        )
    response.raise_for_status()
    return normalize_candles(response.json().get("data", {}).get("candles", []))

def simulate_option_premium_trade(token, setup, trade_date, expiry_dates):
    direction = setup["signal"]
    option_type = "CE" if direction == "CALL" else "PE"
    spot_entry = float(setup["entry"])
    entry_time = pd.Timestamp(setup["confirmation_time"])
    # The confirmation candle is a 10-minute candle stamped with its start time.
    # Enter on the first 5-minute option candle beginning after that candle closes.
    option_entry_time = entry_time + pd.Timedelta(minutes=10)

    eligible_expiries = [d for d in expiry_dates if d >= trade_date]
    if not eligible_expiries:
        return None, "No expired expiry date available for this session"

    expiry_date = min(eligible_expiries)
    contracts = get_expired_option_contracts(token, expiry_date)
    matching = [
        c for c in contracts
        if c.get("instrument_type") == option_type
        and c.get("instrument_key")
        and c.get("strike_price") is not None
    ]
    if not matching:
        return None, f"No {option_type} contracts returned for expiry {expiry_date}"

    # Select the closest listed strike to NIFTY spot at signal confirmation.
    contract = min(
        matching,
        key=lambda c: abs(float(c["strike_price"]) - spot_entry)
    )
    candles = get_expired_option_candles(
        token, contract["instrument_key"], trade_date.isoformat()
    )
    if candles.empty:
        return None, f"No 5-minute premium candles for {contract.get('trading_symbol', option_type)}"

    candles = candles.sort_values("timestamp").reset_index(drop=True)
    eligible = candles.index[candles["timestamp"] >= option_entry_time]
    if len(eligible) == 0:
        return None, "No option candle after the signal confirmation"

    entry_idx = int(eligible[0])
    entry_candle = candles.iloc[entry_idx]
    entry_premium = float(entry_candle["open"])
    if not pd.notna(entry_premium) or entry_premium <= 0:
        return None, "Invalid option entry premium"

    stop_premium = entry_premium * 0.80
    target_premium = entry_premium * 3.00
    exit_price = None
    exit_time = None
    result = "EOD"

    for _, candle in candles.iloc[entry_idx:].iterrows():
        low = float(candle["low"])
        high = float(candle["high"])
        stop_hit = low <= stop_premium
        target_hit = high >= target_premium

        # Conservative: if both levels occur in one 5-minute candle, assume SL first.
        if stop_hit:
            result = "LOSS"
            exit_price = stop_premium
            exit_time = candle["timestamp"]
            break
        if target_hit:
            result = "WIN"
            exit_price = target_premium
            exit_time = candle["timestamp"]
            break

    if exit_price is None:
        last = candles.iloc[-1]
        exit_price = float(last["close"])
        exit_time = last["timestamp"]
        pnl = exit_price - entry_premium
        result = "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "BREAKEVEN"

    pnl = float(exit_price) - entry_premium
    return {
        "Date": trade_date.isoformat(),
        "Signal": direction,
        "Setup": setup["setup"],
        "Option": contract.get("trading_symbol", ""),
        "Expiry": expiry_date.isoformat(),
        "Strike": float(contract["strike_price"]),
        "Lot Size": int(contract.get("lot_size") or 0),
        "Signal Time": entry_time.strftime("%H:%M"),
        "Entry Time": pd.Timestamp(candles.iloc[entry_idx]["timestamp"]).strftime("%H:%M"),
        "Exit Time": pd.Timestamp(exit_time).strftime("%H:%M"),
        "Entry Premium": round(entry_premium, 2),
        "Stop Loss Premium": round(stop_premium, 2),
        "Target Premium": round(target_premium, 2),
        "Exit Premium": round(float(exit_price), 2),
        "Result": result,
        "P&L Points": round(pnl, 2),
        "P&L %": round((pnl / entry_premium) * 100, 2),
        "_exit_timestamp": pd.Timestamp(exit_time)
    }, None

def run_option_premium_backtest(df, token):
    if df.empty:
        return pd.DataFrame(), 0

    expiry_dates = get_expired_expiries(token)
    if not expiry_dates:
        raise ValueError("Upstox returned no expired NIFTY option expiry dates.")
    earliest_supported = min(expiry_dates)
    requested_first_date = pd.Timestamp(df["timestamp"].min()).date()
    if requested_first_date < earliest_supported:
        raise ValueError(
            f"Upstox currently returns only about six months of expired NIFTY "
            f"expiry history. Your selected range starts {requested_first_date}, "
            f"but the earliest expiry currently available is {earliest_supported}. "
            "Choose a more recent date range or use a data provider with older "
            "expired-option history."
        )
    work = df.copy()
    work["date"] = work["timestamp"].dt.date
    trades = []
    skipped = 0

    for trade_date, day_df in work.groupby("date", sort=True):
        day_df = day_df.sort_values("timestamp").reset_index(drop=True)
        setups = get_all_setups(day_df)
        last_exit_time = None

        for setup in setups:
            signal_time = pd.Timestamp(setup["confirmation_time"])
            if last_exit_time is not None and signal_time <= last_exit_time:
                continue

            trade, skip_reason = simulate_option_premium_trade(
                token, setup, trade_date, expiry_dates
            )
            if trade is None:
                skipped += 1
                continue

            last_exit_time = trade.pop("_exit_timestamp")
            trades.append(trade)

    return pd.DataFrame(trades), skipped

# =========================================================
# CHART
# =========================================================

def create_chart(df, support=None, resistance=None, setup=None):
    fig = go.Figure()

    fig.add_trace(go.Candlestick(
        x=df["timestamp"],
        open=df["open"],
        high=df["high"],
        low=df["low"],
        close=df["close"],
        name="NIFTY 50",
        increasing_line_color="#10B981",
        decreasing_line_color="#EF4444"
    ))

    if support is not None:
        fig.add_hline(
            y=support,
            line_color="#3B82F6",
            line_dash="dash",
            annotation_text="SUPPORT",
            annotation_position="bottom left"
        )

    if resistance is not None:
        fig.add_hline(
            y=resistance,
            line_color="#F59E0B",
            line_dash="dash",
            annotation_text="RESISTANCE",
            annotation_position="top left"
        )

    if setup:
        fig.add_hline(
            y=setup["entry"],
            line_color="#10B981",
            line_dash="dot",
            annotation_text="ENTRY"
        )
        fig.add_hline(
            y=setup["stop"],
            line_color="#EF4444",
            line_dash="dot",
            annotation_text="STOP LOSS"
        )
        fig.add_hline(
            y=setup["target"],
            line_color="#A855F7",
            line_dash="dot",
            annotation_text="TARGET"
        )

    # Interactive time controls, range slider, and synchronized crosshair.
    fig.update_layout(
        template="plotly_dark" if theme_choice == "Dark" else "plotly_white",
        height=560,
        margin=dict(l=10, r=10, t=55, b=10),
        hovermode="x unified",
        dragmode="pan",
        clickmode="event+select",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        paper_bgcolor=bg,
        plot_bgcolor=panel,
        font=dict(color=text),
        xaxis=dict(
            title="Time (IST)",
            type="date",
            showspikes=True,
            spikemode="across",
            spikesnap="cursor",
            showline=True,
            rangeslider=dict(visible=True, thickness=0.10),
            rangeselector=dict(
                buttons=[
                    dict(count=30, label="30m", step="minute", stepmode="backward"),
                    dict(count=1, label="1h", step="hour", stepmode="backward"),
                    dict(count=2, label="2h", step="hour", stepmode="backward"),
                    dict(step="all", label="All")
                ],
                x=0,
                y=1.12
            )
        ),
        yaxis=dict(
            title="NIFTY 50 Price",
            fixedrange=False,
            showspikes=True,
            spikemode="across",
            spikesnap="cursor"
        ),
        modebar=dict(
            orientation="v",
            bgcolor="rgba(0,0,0,0)"
        )
    )

    return fig

# =========================================================
# TABS
# =========================================================

tab_live, tab_backtest, tab_rules = st.tabs([
    "📊 LIVE SIGNAL",
    "📈 BACKTEST",
    "📘 STRATEGY RULES"
])

# =========================================================
# LIVE SIGNAL TAB
# =========================================================

with tab_live:

    col1, col2 = st.columns([3, 1])

    with col1:
        st.subheader("NIFTY 50 Live Analysis")

    with col2:
        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    token = get_token()

    if not token:
        st.error(
            "Upstox token missing. Add UPSTOX_ACCESS_TOKEN "
            "in Streamlit Community Cloud → Settings → Secrets."
        )
    else:
        try:
            with st.spinner("Loading NIFTY 50 candles..."):
                live_df = get_live_candles(token, int(now.timestamp()))

            live_df = completed_candles(live_df)

            today_df = live_df[
                live_df["timestamp"].dt.date == now.date()
            ].copy().reset_index(drop=True)

            if today_df.empty:
                st.warning("No completed NIFTY candles available today.")
            else:
                signals = get_all_setups(today_df)
                setup = signals[-1] if signals else None

                opening = today_df[
                    (today_df["timestamp"].dt.hour == 9) &
                    (today_df["timestamp"].dt.minute == 15)
                ]

                if not opening.empty:
                    support = float(opening.iloc[0]["low"])
                    resistance = float(opening.iloc[0]["high"])
                else:
                    support = None
                    resistance = None

                if setup:
                    signal = setup["signal"]

                    if signal == "CALL":
                        st.markdown(
                            '<div class="call-card">'
                            '<h1>🟢 CALL SIGNAL</h1>'
                            '<h3>BULLISH CONFIRMATION</h3>'
                            '</div>',
                            unsafe_allow_html=True
                        )
                    else:
                        st.markdown(
                            '<div class="put-card">'
                            '<h1>🔴 PUT SIGNAL</h1>'
                            '<h3>BEARISH CONFIRMATION</h3>'
                            '</div>',
                            unsafe_allow_html=True
                        )

                    st.markdown(f"**Setup:** {setup['setup']}")

                    a, b, c = st.columns(3)

                    a.metric("ENTRY", f"{setup['entry']:.2f}")
                    b.metric("STOP LOSS", f"{setup['stop']:.2f}")
                    c.metric("TARGET", f"{setup['target']:.2f}")

                    st.success("Confirmation candle completed.")
                else:
                    st.markdown(
                        '<div class="wait-card">'
                        '<h1>🟡 WAIT</h1>'
                        '<h3>WAITING FOR VALID CONFIRMATION</h3>'
                        '</div>',
                        unsafe_allow_html=True
                    )

                    st.info(
                        "No confirmed CALL or PUT setup yet. "
                        "Wait for the next completed 10-minute candle."
                    )

                st.markdown("### 📍 Support & Resistance")

                a, b = st.columns(2)

                if support is not None:
                    a.metric("Opening Candle Support", f"{support:.2f}")
                    b.metric("Opening Candle Resistance", f"{resistance:.2f}")

                st.markdown("### 🕯️ NIFTY 50 Candlestick Chart")

                st.plotly_chart(
                    create_chart(today_df, support, resistance, setup),
                    use_container_width=True,
                    config={
                        "displayModeBar": True,
                        "displaylogo": False,
                        "scrollZoom": True,
                        "doubleClick": "reset",
                        "modeBarButtonsToAdd": [
                            "drawline",
                            "drawopenpath",
                            "eraseshape"
                        ]
                    }
                )

                st.caption(
                    "Only completed 10-minute candles are used. "
                    "Refresh manually to update the analysis."
                )

                st.markdown("### 📋 Today's Confirmed Signals")

                if signals:
                    signal_table = pd.DataFrame([
                        {
                            "Signal": s["signal"],
                            "Setup": s["setup"],
                            "Entry Time": s["confirmation_time"].strftime("%H:%M"),
                            "Entry": round(s["entry"], 2),
                            "Stop Loss": round(s["stop"], 2),
                            "Target": round(s["target"], 2)
                        }
                        for s in signals
                    ])

                    numeric_signal_cols = signal_table.select_dtypes(include="number").columns.tolist()
                    styled_signal_table = signal_table.style.format(
                        precision=2, subset=numeric_signal_cols
                    ).map(
                        style_signed_numbers, subset=numeric_signal_cols
                    )
                    st.dataframe(
                        styled_signal_table,
                        use_container_width=True,
                        hide_index=True
                    )

                    st.metric("Total Signals Today", len(signals))
                else:
                    st.info("No confirmed signals yet.")

        except Exception as e:
            st.error(f"Live data error: {e}")

# =========================================================
# BACKTEST TAB
# =========================================================

with tab_backtest:

    st.subheader("📈 Historical Strategy Backtesting")

    backtest_mode = st.radio(
        "Backtest Instrument",
        ["Option Premium (ATM CE / PE)", "NIFTY Spot Points"],
        horizontal=True,
        index=0,
        key="backtest_instrument_mode"
    )

    if backtest_mode == "Option Premium (ATM CE / PE)":
        st.info(
            "Premium mode: existing NIFTY spot signals select the nearest ATM "
            "CE for CALL or PE for PUT. Entry is the next available 5-minute "
            "option candle open. Stop-loss is 20% below entry premium; target "
            "is 200% profit (3× entry premium). Requires Upstox Plus expired data."
        )
    else:
        st.info(
            "Spot mode: backtest uses NIFTY 50 spot points and the strategy's "
            "existing spot stop/target. It excludes brokerage, taxes and slippage."
        )

    c1, c2 = st.columns(2)

    with c1:
        start_date = st.date_input(
            "Start Date",
            value=date.today() - timedelta(days=30),
            max_value=date.today()
        )

    with c2:
        end_date = st.date_input(
            "End Date",
            value=date.today(),
            max_value=date.today()
        )

    if start_date > end_date:
        st.error("Start date cannot be after end date.")

    else:
        st.markdown("### ⬇️ Export Historical Candle Data")
        st.caption(
            "Download the raw NIFTY 50 10-minute OHLCV candles for the "
            "selected date range. The export is separate from the trade results."
        )

        if st.button(
            "📥 PREPARE HISTORICAL CANDLE CSV",
            use_container_width=True,
            key="prepare_historical_csv"
        ):
            if not token:
                st.error("Please add your Upstox access token first.")
            else:
                try:
                    with st.spinner("Downloading historical NIFTY candles in date chunks..."):
                        export_history = get_historical_data(
                            token, start_date, end_date
                        )

                    if export_history.empty:
                        st.warning("No historical candles found for this date range.")
                        st.session_state.pop("historical_export_data", None)
                    else:
                        st.session_state.historical_export_data = export_history
                        st.success(
                            f"Prepared {len(export_history):,} candles "
                            f"from {export_history['timestamp'].min()} "
                            f"to {export_history['timestamp'].max()}."
                        )
                except Exception as e:
                    st.error(f"Historical data export error: {e}")

        export_history = st.session_state.get(
            "historical_export_data", pd.DataFrame()
        )
        if not export_history.empty:
            export_csv = export_history.to_csv(index=False).encode("utf-8")
            st.download_button(
                "⬇️ DOWNLOAD NIFTY 50 HISTORICAL CANDLES CSV",
                data=export_csv,
                file_name=f"nifty_50_10min_{start_date}_{end_date}.csv",
                mime="text/csv",
                use_container_width=True,
                key="download_historical_candles"
            )

    if start_date <= end_date and st.button("🚀 RUN BACKTEST", type="primary", use_container_width=True):

        if not token:
            st.error("Please add your Upstox access token first.")
        else:
            try:
                with st.spinner("Downloading historical NIFTY candles..."):
                    history = get_historical_data(
                        token, start_date, end_date
                    )

                if history.empty:
                    st.warning("No historical candles found.")
                else:
                    if backtest_mode == "Option Premium (ATM CE / PE)":
                        with st.spinner("Fetching expired ATM option contracts and 5-minute premium candles..."):
                            results, skipped_premium = run_option_premium_backtest(history, token)
                        st.session_state.backtest_skipped_premium = skipped_premium
                        st.session_state.backtest_results_mode = "Option Premium (ATM CE / PE)"
                    else:
                        with st.spinner("Running NIFTY spot strategy backtest..."):
                            results = run_backtest(history)
                        st.session_state.backtest_skipped_premium = 0
                        st.session_state.backtest_results_mode = "NIFTY Spot Points"

                    st.session_state.backtest_results = results

                    if results.empty:
                        st.warning(
                            "No completed option-premium trades were produced. "
                            "Check Plus-plan access, available expiry history and option candle coverage."
                        )
                    else:
                        st.success("Backtest completed successfully!")
                        if st.session_state.get("backtest_skipped_premium", 0):
                            st.warning(
                                f"{st.session_state.backtest_skipped_premium} signal(s) were skipped "
                                "because matching contract or premium candle data was unavailable."
                            )

            except Exception as e:
                st.error(f"Backtest error: {e}")

    results = st.session_state.get(
        "backtest_results", pd.DataFrame()
    )

    if not results.empty:

        total = len(results)
        wins = int((results["Result"] == "WIN").sum())
        losses = int((results["Result"] == "LOSS").sum())
        breakeven = int((results["Result"] == "BREAKEVEN").sum())

        calls = int((results["Signal"] == "CALL").sum())
        puts = int((results["Signal"] == "PUT").sum())

        win_rate = wins / total * 100
        net_points = results["P&L Points"].sum()

        results_mode = st.session_state.get("backtest_results_mode", backtest_mode)
        st.markdown("### 📊 Performance Dashboard")

        m1, m2, m3 = st.columns(3)
        m1.metric("Total Trades", total)
        m2.metric("Win Rate", f"{win_rate:.2f}%")

        net_color = "#10B981" if net_points > 0 else "#EF4444" if net_points < 0 else muted
        net_sign = "+" if net_points > 0 else ""
        net_label = "Net Premium Points" if results_mode == "Option Premium (ATM CE / PE)" else "Net Points"
        m3.markdown(
            f"""<div class="metric-card">
                <div class="metric-label">{net_label}</div>
                <div style="color:{net_color};font-size:25px;font-weight:800;">
                    {net_sign}{net_points:.2f}
                </div>
            </div>""",
            unsafe_allow_html=True
        )

        # Total points accumulated by winning and losing trades.
        winning_points = results.loc[
            results["Result"] == "WIN", "P&L Points"
        ].sum()
        losing_points = abs(results.loc[
            results["Result"] == "LOSS", "P&L Points"
        ].sum())

        m4, m5, m6 = st.columns(3)
        m4.metric("Winning Trades", wins)
        m5.metric("Losing Trades", losses)
        m6.metric("Breakeven", breakeven)

        st.markdown("### 🎯 Winning & Losing Premium Points" if results_mode == "Option Premium (ATM CE / PE)" else "### 🎯 Winning & Losing Points")
        p1, p2 = st.columns(2)
        p1.metric("Total Winning Points", f"+{winning_points:.2f}")
        p2.metric("Total Losing Points", f"-{losing_points:.2f}")

        m7, m8 = st.columns(2)
        m7.metric("CALL Trades", calls)
        m8.metric("PUT Trades", puts)

        st.markdown("### 🥧 Trade Results")

        chart = go.Figure(data=[go.Pie(
            labels=["Wins", "Losses", "Breakeven"],
            values=[wins, losses, breakeven],
            hole=0.55,
            marker=dict(colors=["#10B981", "#EF4444", "#F59E0B"])
        )])

        chart.update_layout(
            template="plotly_dark" if theme_choice == "Dark" else "plotly_white",
            height=330,
            paper_bgcolor=bg,
            font=dict(color=text)
        )

        st.plotly_chart(chart, use_container_width=True)

        st.markdown("### 📋 Complete Trade History")

        numeric_result_cols = results.select_dtypes(include="number").columns.tolist()
        styled_results = results.style.format(
            precision=2, subset=numeric_result_cols
        ).map(
            style_signed_numbers, subset=numeric_result_cols
        )
        st.dataframe(
            styled_results,
            use_container_width=True,
            hide_index=True
        )

        csv = results.to_csv(index=False).encode("utf-8")

        st.download_button(
            "⬇️ Download Trade History CSV",
            data=csv,
            file_name="nifty_backtest_results.csv",
            mime="text/csv",
            use_container_width=True
        )

        if results_mode == "Option Premium (ATM CE / PE)":
            st.caption(
                "Premium backtest uses actual 5-minute expired option OHLC candles. "
                "If SL and target are both touched in one candle, SL is assumed first. "
                "Open trades are closed at the final available option candle close. "
                "P&L is premium points per unit, before brokerage, taxes and slippage; "
                "lot size is shown separately."
            )
        else:
            st.caption(
                "If stop-loss and target are both touched in the same 10-minute candle, "
                "the backtest assumes stop-loss first. Trades still open at the end of "
                "the day are closed at the final available candle close."
            )

# =========================================================
# STRATEGY RULES TAB
# =========================================================

with tab_rules:

    st.subheader("📘 Your Trading Strategy")

    st.markdown("""
    ### 1. First Candle Support and Resistance

    - First 10-minute candle: 09:15–09:25.
    - Full wick high = Resistance.
    - Full wick low = Support.

    ### 2. Support Bounce → CALL 🟢

    - Price returns to support.
    - Wick can touch or cross support.
    - Candle closes above support and inside the opening range.
    - Next completed bullish candle must close above the setup candle high.

    ### 3. Resistance Rejection → PUT 🔴

    - Price returns to resistance.
    - Wick can touch or cross resistance.
    - Candle closes below resistance and inside the opening range.
    - Next completed bearish candle must close below the setup candle low.

    ### 4. Resistance Breakout + Retest → CALL 🟢

    - Candle closes above resistance.
    - Later candle retests resistance.
    - Retest candle closes above resistance.
    - Next bullish confirmation candle closes above retest candle high.

    ### 5. Support Breakdown + Retest → PUT 🔴

    - Candle closes below support.
    - Later candle retests support.
    - Retest candle closes below support.
    - Next bearish confirmation candle closes below retest candle low.

    ### 6. Opening Candle Support / Resistance Pullback (valid through 10:05 AM)

    - Opening 09:15 candle high = resistance; low = support.
    - CALL: price tests support, moves upward without reaching opening resistance, returns to support, then a strong bullish candle confirms by closing above the pullback candle high.
    - PUT: price tests resistance, moves downward without reaching opening support, returns to resistance, then a strong bearish candle confirms by closing below the pullback candle low.
    - Additional PUT: after the first candle, price starts near opening support, moves up to opening resistance, and a strong bearish candle rejects resistance while closing below it.
    - For this additional PUT, stop-loss is the rejection candle high; target uses 1:4 risk/reward.
    - Strong candle = body at least 60% of its range and close in the outer 25% of its range.
    - Opening-level setup confirmation must occur no later than the 10:05 candle timestamp.
    - Stop-loss = pullback/retest candle extreme; target = 1:4 risk/reward.

    ### 7. Opening Candle Levels: Full-Day Breakout / Breakdown + Retest

    - The first 09:15–09:25 candle high remains the permanent opening resistance for the entire day.
    - The first 09:15–09:25 candle low remains the permanent opening support for the entire day.
    - CALL: a completed candle must close above opening resistance; a later candle must retest that exact level and close above it; the next completed bullish candle must close above the retest candle high.
    - PUT: a completed candle must close below opening support; a later candle must retest that exact level and close below it; the next completed bearish candle must close below the retest candle low.
    - A close back inside the opening range before a valid retest invalidates that breakout/breakdown attempt.
    - These opening levels are never changed by dynamic swing levels or broken-level tracking.

    ### 8. Dynamic Support / Resistance: Full-Day Breakout + Retest

    - Independently identify new dynamic support and resistance from confirmed price swings throughout the day.
    - Continue looking for dynamic resistance breakouts, support breakdowns, and retests for CALL / PUT signals.
    - Dynamic level changes must not overwrite the permanent opening candle high and low.
    - The existing opening-candle pullback pattern remains limited to its existing 10:05 AM cutoff.

    ### 9. Risk Management
    """)

    st.warning(
        "This application provides rule-based signals, not guaranteed "
        "predictions. Test thoroughly in paper trading before considering "
        "any live use."
    )

# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "NIFTY AI TRADING | Rule-based strategy | "
    "10-minute candles | CALL / PUT / WAIT"
)